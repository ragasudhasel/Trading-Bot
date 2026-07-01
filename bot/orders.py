# trading_bot/bot/orders.py
"""
Order management layer.

Translates validated, domain-level parameters into Binance API calls
and formats the resulting response for human-readable output.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Optional

from .client import BinanceClient, BinanceAPIError, NetworkError

logger = logging.getLogger("trading_bot.orders")


# ── Response formatter ────────────────────────────────────────────────────────

def _format_order_response(order: dict) -> str:
    """Return a multi-line human-readable summary of an order response."""
    avg_price = order.get("avgPrice") or order.get("price") or "N/A"
    lines = [
        "",
        "+----------------------------------------------------+",
        "|            ORDER RESPONSE DETAILS                  |",
        "+----------------------------------------------------+",
        f"  Order ID      : {order.get('orderId', 'N/A')}",
        f"  Client Ord ID : {order.get('clientOrderId', 'N/A')}",
        f"  Symbol        : {order.get('symbol', 'N/A')}",
        f"  Side          : {order.get('side', 'N/A')}",
        f"  Type          : {order.get('type', 'N/A')}",
        f"  Status        : {order.get('status', 'N/A')}",
        f"  Orig Qty      : {order.get('origQty', 'N/A')}",
        f"  Executed Qty  : {order.get('executedQty', 'N/A')}",
        f"  Avg Price     : {avg_price}",
        f"  Time In Force : {order.get('timeInForce', 'N/A')}",
        f"  Update Time   : {order.get('updateTime', 'N/A')}",
        "----------------------------------------------------",
    ]
    return "\n".join(lines)


# ── OrderManager ──────────────────────────────────────────────────────────────

class OrderManager:
    """
    Orchestrates order placement using a BinanceClient instance.

    Each method corresponds to one order type and performs:
    1. API parameter assembly
    2. Delegated API call via BinanceClient
    3. Structured logging of request/response
    4. Response formatting
    """

    def __init__(self, client: BinanceClient) -> None:
        self._client = client

    # ── Internal helper ───────────────────────────────────────────────────────

    def _execute(self, **api_params) -> dict:
        """Call client.place_order and handle exceptions uniformly."""
        try:
            response = self._client.place_order(**api_params)
            logger.info(
                "Order placed successfully | orderId=%s | status=%s",
                response.get("orderId"),
                response.get("status"),
            )
            return response
        except BinanceAPIError as exc:
            logger.error("Binance API error: %s", exc)
            raise
        except NetworkError as exc:
            logger.error("Network error while placing order: %s", exc)
            raise

    # ── Public order methods ──────────────────────────────────────────────────

    def place_market_order(
        self,
        symbol: str,
        side: str,
        quantity: Decimal,
    ) -> dict:
        """
        Place a MARKET order.

        Parameters
        ----------
        symbol   : Trading pair, e.g. BTCUSDT.
        side     : 'BUY' or 'SELL'.
        quantity : Contract quantity (Decimal).
        """
        logger.info(
            "Submitting MARKET order | symbol=%s | side=%s | qty=%s",
            symbol, side, quantity,
        )
        return self._execute(
            symbol=symbol,
            side=side,
            type="MARKET",
            quantity=str(quantity),
        )

    def place_limit_order(
        self,
        symbol: str,
        side: str,
        quantity: Decimal,
        price: Decimal,
        time_in_force: str = "GTC",
    ) -> dict:
        """
        Place a LIMIT order.

        Parameters
        ----------
        symbol        : Trading pair, e.g. BTCUSDT.
        side          : 'BUY' or 'SELL'.
        quantity      : Contract quantity (Decimal).
        price         : Limit price (Decimal).
        time_in_force : 'GTC' (default), 'IOC', or 'FOK'.
        """
        logger.info(
            "Submitting LIMIT order | symbol=%s | side=%s | qty=%s | price=%s | TIF=%s",
            symbol, side, quantity, price, time_in_force,
        )
        return self._execute(
            symbol=symbol,
            side=side,
            type="LIMIT",
            quantity=str(quantity),
            price=str(price),
            timeInForce=time_in_force,
        )

    def place_stop_market_order(
        self,
        symbol: str,
        side: str,
        quantity: Decimal,
        stop_price: Decimal,
    ) -> dict:
        """
        Place a STOP_MARKET order (bonus order type).

        Parameters
        ----------
        symbol     : Trading pair, e.g. BTCUSDT.
        side       : 'BUY' or 'SELL'.
        quantity   : Contract quantity (Decimal).
        stop_price : Trigger price (Decimal).
        """
        logger.info(
            "Submitting STOP_MARKET order | symbol=%s | side=%s | qty=%s | stop_price=%s",
            symbol, side, quantity, stop_price,
        )
        return self._execute(
            symbol=symbol,
            side=side,
            type="STOP_MARKET",
            quantity=str(quantity),
            stopPrice=str(stop_price),
        )

    # ── Convenience methods ───────────────────────────────────────────────────

    def dispatch(self, validated_params: dict) -> dict:
        """
        Route to the correct order method based on validated_params['order_type'].

        Parameters
        ----------
        validated_params : Output of validators.validate_order_params().
        """
        order_type  = validated_params["order_type"]
        symbol      = validated_params["symbol"]
        side        = validated_params["side"]
        quantity    = validated_params["quantity"]
        price       = validated_params.get("price")
        stop_price  = validated_params.get("stop_price")

        if order_type == "MARKET":
            return self.place_market_order(symbol, side, quantity)
        elif order_type == "LIMIT":
            return self.place_limit_order(symbol, side, quantity, price)
        elif order_type == "STOP_MARKET":
            return self.place_stop_market_order(symbol, side, quantity, stop_price)
        else:
            raise ValueError(f"Unsupported order type: {order_type}")

    @staticmethod
    def format_response(order: dict) -> str:
        """Return a printable summary string for an order response dict."""
        return _format_order_response(order)
