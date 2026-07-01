#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# trading_bot/interactive_cli.py
"""
Enhanced Interactive CLI — Bonus UX Feature
============================================

A fully interactive, menu-driven terminal experience using questionary.
Guides the user step-by-step through order placement with live validation,
coloured prompts, and a TWAP wizard.

Run:
    python interactive_cli.py
"""

from __future__ import annotations

import io
import logging
import os
import sys
import time
from decimal import Decimal
from pathlib import Path

# Windows UTF-8
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import questionary
    from questionary import Style
except ImportError:
    print("\n[ERROR] questionary is not installed.")
    print("Run:  pip install questionary")
    sys.exit(1)

from dotenv import load_dotenv

from bot.client import BinanceClient, BinanceAPIError, NetworkError
from bot.logging_config import setup_logging
from bot.orders import OrderManager
from bot.twap import TWAPExecutor
from bot.validators import validate_order_params, validate_symbol, validate_quantity, validate_price

load_dotenv()
LOG_DIR  = os.getenv("LOG_DIR",  "logs")
LOG_FILE = os.getenv("LOG_FILE", "trading_bot.log")

# ── Custom style ──────────────────────────────────────────────────────────────
BOT_STYLE = Style([
    ("qmark",        "fg:#00d7ff bold"),
    ("question",     "fg:#ffffff bold"),
    ("answer",       "fg:#00ff87 bold"),
    ("pointer",      "fg:#00d7ff bold"),
    ("highlighted",  "fg:#00d7ff bold"),
    ("selected",     "fg:#00ff87"),
    ("separator",    "fg:#444444"),
    ("instruction",  "fg:#888888"),
    ("text",         ""),
    ("disabled",     "fg:#858585 italic"),
])

BANNER = r"""
  ___  _                           ___     _
 | _ )(_) _ _   __ _  _ _   ____ | __|  _| |_ _  _ _ _ ___  ___
 | _ \| || ' \ / _` || ' \ / ___ | _|  |_  _| || | '_/ -_)(_-<
 |___/|_||_||_|\__,_||_||_|\___ ||_|     |_| \_,_|_| \___||__/
         Testnet Trading Bot  |  Interactive Mode  v1.0
"""


# ── Helpers ───────────────────────────────────────────────────────────────────

def print_banner():
    print("\033[36m" + BANNER + "\033[0m")


def success(msg: str):
    print(f"\n  \033[32m[OK]\033[0m  {msg}\n")


def error(msg: str):
    print(f"\n  \033[31m[ERR]\033[0m {msg}\n")


def info(msg: str):
    print(f"  \033[34m[..]\033[0m  {msg}")


def hr():
    print("  " + "-" * 56)


def print_response(response: dict):
    print()
    hr()
    print("  ORDER CONFIRMED")
    hr()
    print(f"  Order ID     : {response.get('orderId', 'N/A')}")
    print(f"  Symbol       : {response.get('symbol', 'N/A')}")
    print(f"  Side         : {response.get('side', 'N/A')}")
    print(f"  Type         : {response.get('type', 'N/A')}")
    print(f"  Status       : {response.get('status', 'N/A')}")
    print(f"  Qty Exec.    : {response.get('executedQty', 'N/A')}")
    avg = response.get("avgPrice") or response.get("price") or "N/A"
    print(f"  Avg Price    : {avg}")
    hr()
    print()


# ── Credential loading ────────────────────────────────────────────────────────

def get_credentials(logger) -> tuple[str, str]:
    api_key    = os.getenv("BINANCE_API_KEY", "").strip()
    api_secret = os.getenv("BINANCE_API_SECRET", "").strip()

    if not api_key:
        api_key = questionary.text(
            "Binance Testnet API Key:",
            style=BOT_STYLE,
            validate=lambda v: True if v.strip() else "API Key cannot be empty.",
        ).ask()

    if not api_secret:
        api_secret = questionary.password(
            "Binance Testnet API Secret:",
            style=BOT_STYLE,
            validate=lambda v: True if v.strip() else "API Secret cannot be empty.",
        ).ask()

    if not api_key or not api_secret:
        error("Credentials are required. Exiting.")
        sys.exit(1)

    return api_key.strip(), api_secret.strip()


# ── Validators for questionary ────────────────────────────────────────────────

def _val_symbol(val: str) -> bool | str:
    try:
        validate_symbol(val)
        return True
    except ValueError as e:
        return str(e)

def _val_quantity(val: str) -> bool | str:
    try:
        validate_quantity(val)
        return True
    except ValueError as e:
        return str(e)

def _val_price(val: str) -> bool | str:
    try:
        validate_price(val)
        return True
    except ValueError as e:
        return str(e)

def _val_positive_int(val: str) -> bool | str:
    try:
        n = int(val)
        if n < 2:
            return "Must be at least 2 slices."
        return True
    except ValueError:
        return "Must be a whole number."

def _val_positive_float(val: str) -> bool | str:
    try:
        f = float(val)
        if f <= 0:
            return "Must be > 0."
        return True
    except ValueError:
        return "Must be a positive number."


# ── Flows ─────────────────────────────────────────────────────────────────────

def flow_place_order(manager: OrderManager, logger) -> None:
    """Interactive single-order placement."""
    hr()
    print("  PLACE ORDER\n")

    symbol = questionary.text(
        "Symbol (e.g. BTCUSDT):", style=BOT_STYLE, validate=_val_symbol
    ).ask()
    if not symbol:
        return
    symbol = symbol.strip().upper()

    side = questionary.select(
        "Side:", choices=["BUY", "SELL"], style=BOT_STYLE
    ).ask()
    if not side:
        return

    order_type = questionary.select(
        "Order Type:",
        choices=[
            questionary.Choice("MARKET  — execute immediately at market price", "MARKET"),
            questionary.Choice("LIMIT   — execute at a specific price",          "LIMIT"),
            questionary.Choice("STOP_MARKET — trigger a market order at stop",   "STOP_MARKET"),
        ],
        style=BOT_STYLE,
    ).ask()
    if not order_type:
        return

    quantity = questionary.text(
        "Quantity:", style=BOT_STYLE, validate=_val_quantity
    ).ask()
    if not quantity:
        return

    price      = None
    stop_price = None

    if order_type == "LIMIT":
        price_raw = questionary.text(
            "Limit Price:", style=BOT_STYLE, validate=_val_price
        ).ask()
        if not price_raw:
            return
        price = price_raw

    if order_type == "STOP_MARKET":
        sp_raw = questionary.text(
            "Stop Trigger Price:", style=BOT_STYLE, validate=_val_price
        ).ask()
        if not sp_raw:
            return
        stop_price = sp_raw

    # Confirm
    print()
    hr()
    print(f"  Confirm Order:")
    print(f"    {side} {quantity} {symbol}  |  {order_type}", end="")
    if price:
        print(f"  @ {price}", end="")
    if stop_price:
        print(f"  stop @ {stop_price}", end="")
    print()
    hr()

    confirmed = questionary.confirm("Submit this order?", default=True, style=BOT_STYLE).ask()
    if not confirmed:
        info("Order cancelled.")
        return

    try:
        from bot.validators import validate_order_params
        params   = validate_order_params(symbol, side, order_type, quantity, price, stop_price)
        response = manager.dispatch(params)
        print_response(response)
        success(f"Order {response.get('orderId')} placed — status: {response.get('status')}")
    except ValueError as e:
        error(f"Validation: {e}")
    except BinanceAPIError as e:
        error(f"Binance API [{e.code}]: {e.message}")
    except NetworkError as e:
        error(f"Network error: {e}")


def flow_twap(manager: OrderManager, logger) -> None:
    """Interactive TWAP wizard."""
    hr()
    print("  TWAP ORDER WIZARD\n")
    print("  Splits your order into timed slices to reduce market impact.\n")

    symbol = questionary.text(
        "Symbol (e.g. BTCUSDT):", style=BOT_STYLE, validate=_val_symbol
    ).ask()
    if not symbol:
        return
    symbol = symbol.strip().upper()

    side = questionary.select("Side:", choices=["BUY", "SELL"], style=BOT_STYLE).ask()
    if not side:
        return

    total_qty = questionary.text(
        "Total Quantity:", style=BOT_STYLE, validate=_val_quantity
    ).ask()
    if not total_qty:
        return

    num_slices = questionary.text(
        "Number of slices (>=2):", default="5", style=BOT_STYLE, validate=_val_positive_int
    ).ask()
    if not num_slices:
        return

    interval = questionary.text(
        "Interval between slices (seconds):", default="60", style=BOT_STYLE, validate=_val_positive_float
    ).ask()
    if not interval:
        return

    use_limit = questionary.confirm("Use LIMIT price per slice? (No = MARKET)", default=False, style=BOT_STYLE).ask()
    price = None
    if use_limit:
        price_raw = questionary.text("Limit price per slice:", style=BOT_STYLE, validate=_val_price).ask()
        if price_raw:
            price = Decimal(price_raw)

    dry_run = questionary.confirm(
        "Dry-run mode? (simulate without real orders)", default=False, style=BOT_STYLE
    ).ask()

    executor = TWAPExecutor(
        client=manager._client,
        symbol=symbol,
        side=side,
        total_quantity=Decimal(total_qty),
        num_slices=int(num_slices),
        interval_seconds=float(interval),
        price=price,
    )

    print(executor.summary())

    confirmed = questionary.confirm("Begin TWAP execution?", default=True, style=BOT_STYLE).ask()
    if not confirmed:
        info("TWAP cancelled.")
        return

    def on_slice(idx: int, resp: dict):
        print(f"  Slice {idx} done — orderId={resp.get('orderId')} | status={resp.get('status')}")

    executor.on_slice_done = on_slice

    info("Starting TWAP execution...")
    results = executor.run(dry_run=dry_run)

    hr()
    print(f"  TWAP complete: {len(results)} slices executed")
    for r in results:
        if "error" in r:
            print(f"    Slice {r['slice']}: ERROR — {r['error']}")
        else:
            print(f"    Slice {r.get('slice')}: orderId={r.get('orderId')} | status={r.get('status')} | qty={r.get('origQty')}")
    hr()
    success("TWAP execution finished.")


def flow_account_info(client: BinanceClient, logger) -> None:
    """Show account summary."""
    try:
        info("Fetching account info...")
        data = client.get_account_info()
    except (BinanceAPIError, NetworkError) as e:
        error(str(e))
        return

    print()
    hr()
    print("  ACCOUNT SUMMARY")
    hr()
    print(f"  Total Wallet Balance   : {data.get('totalWalletBalance')} USDT")
    print(f"  Total Margin Balance   : {data.get('totalMarginBalance')} USDT")
    print(f"  Available Balance      : {data.get('availableBalance')} USDT")
    print(f"  Unrealised PnL         : {data.get('totalUnrealizedProfit')} USDT")
    assets = [a for a in data.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
    if assets:
        print("\n  Non-zero Assets:")
        for a in assets:
            print(f"    {a['asset']:<6} | wallet={a['walletBalance']} | avail={a['availableBalance']}")
    hr()
    print()


def flow_open_orders(client: BinanceClient, logger) -> None:
    """Show open orders."""
    symbol_filter = questionary.text(
        "Filter by symbol? (leave blank for all):", style=BOT_STYLE, default=""
    ).ask()
    symbol_filter = symbol_filter.strip().upper() or None

    try:
        orders = client.get_open_orders(symbol=symbol_filter)
    except (BinanceAPIError, NetworkError) as e:
        error(str(e))
        return

    if not orders:
        info("No open orders found.")
        return

    print()
    hr()
    print(f"  OPEN ORDERS ({len(orders)})")
    hr()
    for o in orders:
        print(
            f"  [{o['orderId']}] {o['symbol']} | {o['side']} {o['type']} "
            f"| qty={o['origQty']} | price={o.get('price','N/A')} | {o['status']}"
        )
    hr()
    print()


def flow_ping(client: BinanceClient) -> None:
    info("Pinging testnet...")
    if client.ping():
        success("Testnet is reachable!")
    else:
        error("Testnet unreachable. Check your connection.")


def flow_price(client: BinanceClient) -> None:
    symbol = questionary.text(
        "Symbol (e.g. BTCUSDT):", style=BOT_STYLE, validate=_val_symbol
    ).ask()
    if not symbol:
        return
    try:
        data = client.get_symbol_price(symbol.strip().upper())
        success(f"{data['symbol']}  ->  {data['price']} USDT")
    except (BinanceAPIError, NetworkError) as e:
        error(str(e))


# ── Main loop ─────────────────────────────────────────────────────────────────

MENU_CHOICES = [
    questionary.Choice("Place Order   (MARKET / LIMIT / STOP_MARKET)", "order"),
    questionary.Choice("TWAP Wizard   (split order across time)",       "twap"),
    questionary.Choice("Account Info",                                  "account"),
    questionary.Choice("Open Orders",                                   "open_orders"),
    questionary.Choice("Mark Price",                                    "price"),
    questionary.Choice("Ping Testnet",                                  "ping"),
    questionary.Separator(),
    questionary.Choice("Exit", "exit"),
]


def main() -> None:
    print_banner()
    logger = setup_logging(log_dir=LOG_DIR, log_file=LOG_FILE)

    api_key, api_secret = get_credentials(logger)
    client  = BinanceClient(api_key=api_key, api_secret=api_secret)
    manager = OrderManager(client)

    success("Credentials loaded. Welcome to the Trading Bot!")

    while True:
        print()
        choice = questionary.select(
            "Main Menu — what would you like to do?",
            choices=MENU_CHOICES,
            style=BOT_STYLE,
        ).ask()

        if choice is None or choice == "exit":
            print("\n  Goodbye!\n")
            break
        elif choice == "order":
            flow_place_order(manager, logger)
        elif choice == "twap":
            flow_twap(manager, logger)
        elif choice == "account":
            flow_account_info(client, logger)
        elif choice == "open_orders":
            flow_open_orders(client, logger)
        elif choice == "price":
            flow_price(client)
        elif choice == "ping":
            flow_ping(client)


if __name__ == "__main__":
    main()
