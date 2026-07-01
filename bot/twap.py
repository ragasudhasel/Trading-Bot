# trading_bot/bot/twap.py
"""
TWAP (Time-Weighted Average Price) Order Executor — Bonus Order Type
=====================================================================

Splits a large order into N equal child slices and submits them at
regular intervals to minimise market impact.

Strategy
--------
  total_quantity / num_slices  → each slice
  interval_seconds             → sleep between slices
  order_type                   → MARKET (default) or LIMIT per slice

The executor runs synchronously (blocking). Use in a thread/process
if you need concurrency.
"""

from __future__ import annotations

import logging
import time
from decimal import Decimal, ROUND_DOWN
from typing import Callable, Optional

from .client import BinanceClient, BinanceAPIError, NetworkError
from .orders import OrderManager

logger = logging.getLogger("trading_bot.twap")


class TWAPExecutor:
    """
    Execute a TWAP strategy on Binance Futures Testnet.

    Parameters
    ----------
    client           : Authenticated BinanceClient instance.
    symbol           : Trading pair, e.g. 'BTCUSDT'.
    side             : 'BUY' or 'SELL'.
    total_quantity   : Total contract quantity to execute.
    num_slices       : Number of child orders to split into.
    interval_seconds : Time to wait between slices (seconds).
    price            : Limit price per slice (None = MARKET slices).
    qty_precision    : Decimal places for slice quantity rounding.
    on_slice_done    : Optional callback(slice_idx, response) called after each slice.
    """

    def __init__(
        self,
        client: BinanceClient,
        symbol: str,
        side: str,
        total_quantity: Decimal,
        num_slices: int = 5,
        interval_seconds: float = 60.0,
        price: Optional[Decimal] = None,
        qty_precision: int = 3,
        on_slice_done: Optional[Callable[[int, dict], None]] = None,
    ) -> None:
        if num_slices < 2:
            raise ValueError("num_slices must be >= 2 for a TWAP strategy.")
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be > 0.")
        if total_quantity <= 0:
            raise ValueError("total_quantity must be > 0.")

        self.client           = client
        self.manager          = OrderManager(client)
        self.symbol           = symbol.upper()
        self.side             = side.upper()
        self.total_quantity   = total_quantity
        self.num_slices       = num_slices
        self.interval_seconds = interval_seconds
        self.price            = price
        self.qty_precision    = qty_precision
        self.on_slice_done    = on_slice_done

        # Compute per-slice quantity (floor to avoid overshoot)
        quantum = Decimal(10) ** -qty_precision
        self._slice_qty = (total_quantity / num_slices).quantize(quantum, rounding=ROUND_DOWN)
        # Any leftover (due to rounding) added to the final slice
        self._last_slice_qty = total_quantity - self._slice_qty * (num_slices - 1)

    # ── Public ────────────────────────────────────────────────────────────────

    @property
    def slice_quantity(self) -> Decimal:
        return self._slice_qty

    @property
    def estimated_duration_seconds(self) -> float:
        return self.interval_seconds * (self.num_slices - 1)

    def run(self, dry_run: bool = False) -> list[dict]:
        """
        Execute all TWAP slices and return a list of order responses.

        Parameters
        ----------
        dry_run : If True, simulate without sending real orders (for testing).

        Returns
        -------
        List of order response dicts (one per slice).
        """
        results: list[dict] = []
        order_type = "LIMIT" if self.price else "MARKET"

        logger.info(
            "TWAP START | symbol=%s | side=%s | total_qty=%s | slices=%d "
            "| interval=%ss | type=%s | dry_run=%s",
            self.symbol, self.side, self.total_quantity,
            self.num_slices, self.interval_seconds, order_type, dry_run,
        )

        for i in range(self.num_slices):
            qty = self._last_slice_qty if i == self.num_slices - 1 else self._slice_qty
            slice_num = i + 1

            logger.info(
                "TWAP slice %d/%d | qty=%s | symbol=%s | side=%s",
                slice_num, self.num_slices, qty, self.symbol, self.side,
            )

            if dry_run:
                response = {
                    "orderId":      f"DRY_RUN_{slice_num}",
                    "symbol":       self.symbol,
                    "side":         self.side,
                    "type":         order_type,
                    "origQty":      str(qty),
                    "executedQty":  str(qty),
                    "status":       "FILLED (simulated)",
                    "avgPrice":     str(self.price or "MARKET"),
                    "timeInForce":  "GTC",
                    "updateTime":   int(time.time() * 1000),
                    "slice":        slice_num,
                }
            else:
                try:
                    if self.price:
                        response = self.manager.place_limit_order(
                            self.symbol, self.side, qty, self.price
                        )
                    else:
                        response = self.manager.place_market_order(
                            self.symbol, self.side, qty
                        )
                    response["slice"] = slice_num
                except (BinanceAPIError, NetworkError) as exc:
                    logger.error("TWAP slice %d FAILED: %s", slice_num, exc)
                    results.append({"slice": slice_num, "error": str(exc)})
                    if i < self.num_slices - 1:
                        time.sleep(self.interval_seconds)
                    continue

            results.append(response)
            logger.info(
                "TWAP slice %d/%d complete | orderId=%s | status=%s",
                slice_num, self.num_slices,
                response.get("orderId"), response.get("status"),
            )

            if self.on_slice_done:
                try:
                    self.on_slice_done(slice_num, response)
                except Exception as cb_exc:
                    logger.warning("on_slice_done callback error: %s", cb_exc)

            # Sleep between slices (not after the last one)
            if i < self.num_slices - 1:
                logger.info("TWAP sleeping %ss before next slice...", self.interval_seconds)
                time.sleep(self.interval_seconds)

        filled    = sum(1 for r in results if "error" not in r)
        errored   = len(results) - filled
        total_executed = sum(
            Decimal(str(r.get("executedQty", 0)))
            for r in results if "error" not in r
        )

        logger.info(
            "TWAP COMPLETE | slices_filled=%d/%d | errors=%d | total_executed_qty=%s",
            filled, self.num_slices, errored, total_executed,
        )
        return results

    def summary(self) -> str:
        """Return a human-readable TWAP plan summary (before execution)."""
        order_type = "LIMIT @ " + str(self.price) if self.price else "MARKET"
        dur = self.estimated_duration_seconds
        lines = [
            "",
            "+--------------------------------------------------+",
            "|              TWAP EXECUTION PLAN                |",
            "+--------------------------------------------------+",
            f"  Symbol          : {self.symbol}",
            f"  Side            : {self.side}",
            f"  Total Quantity  : {self.total_quantity}",
            f"  Slices          : {self.num_slices}",
            f"  Per-Slice Qty   : {self._slice_qty} (last: {self._last_slice_qty})",
            f"  Interval        : {self.interval_seconds}s",
            f"  Est. Duration   : {dur:.0f}s ({dur/60:.1f} min)",
            f"  Order Type      : {order_type}",
            "--------------------------------------------------",
        ]
        return "\n".join(lines)
