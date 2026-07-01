#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# trading_bot/cli.py
"""
CLI entry point for the Binance Futures Testnet Trading Bot.

Usage examples
--------------
# Market BUY
python cli.py place-order --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

# Limit SELL
python cli.py place-order --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.01 --price 3200

# Stop-Market BUY (bonus)
python cli.py place-order --symbol BTCUSDT --side BUY --type STOP_MARKET --quantity 0.001 --stop-price 95000

# Account info
python cli.py account-info

# Ping testnet
python cli.py ping

# List open orders
python cli.py open-orders --symbol BTCUSDT
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import click
from dotenv import load_dotenv

# ── Windows UTF-8 stdout fix ─────────────────────────────────────────────────
import io
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ── Path bootstrap (allow running from repo root) ─────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parent))

from bot.client import BinanceClient, BinanceAPIError, NetworkError
from bot.logging_config import setup_logging
from bot.orders import OrderManager
from bot.validators import validate_order_params

# ── Environment ───────────────────────────────────────────────────────────────
load_dotenv()                          # reads .env in CWD if present

LOG_DIR  = os.getenv("LOG_DIR",  "logs")
LOG_FILE = os.getenv("LOG_FILE", "trading_bot.log")


# ── Shared Click context ──────────────────────────────────────────────────────

class BotContext:
    """Holds shared objects passed through Click's context object."""

    def __init__(self, client: BinanceClient, manager: OrderManager, logger) -> None:
        self.client  = client
        self.manager = manager
        self.logger  = logger


pass_ctx = click.make_pass_decorator(BotContext)


# ── Root group ────────────────────────────────────────────────────────────────

@click.group()
@click.option(
    "--api-key",
    envvar="BINANCE_API_KEY",
    required=True,
    help="Binance Testnet API Key (or set BINANCE_API_KEY env var).",
)
@click.option(
    "--api-secret",
    envvar="BINANCE_API_SECRET",
    required=True,
    help="Binance Testnet API Secret (or set BINANCE_API_SECRET env var).",
)
@click.option(
    "--base-url",
    default="https://testnet.binancefuture.com",
    show_default=True,
    help="Binance Futures Testnet base URL.",
)
@click.option(
    "--log-level",
    type=click.Choice(["DEBUG", "INFO", "WARNING", "ERROR"], case_sensitive=False),
    default="INFO",
    show_default=True,
    help="Console log verbosity.",
)
@click.pass_context
def cli(ctx: click.Context, api_key: str, api_secret: str, base_url: str, log_level: str) -> None:
    """
    \b
    ============================================================
         Binance Futures Testnet Trading Bot  v1.0
    ============================================================
    Place MARKET, LIMIT, or STOP_MARKET orders on USDT-M futures.
    """
    import logging
    level  = getattr(logging, log_level.upper(), logging.INFO)
    logger = setup_logging(log_dir=LOG_DIR, log_file=LOG_FILE, console_level=level)

    client  = BinanceClient(api_key=api_key, api_secret=api_secret, base_url=base_url)
    manager = OrderManager(client)
    ctx.obj = BotContext(client=client, manager=manager, logger=logger)


# ── place-order command ───────────────────────────────────────────────────────

@cli.command("place-order")
@click.option("--symbol",     required=True,  help="Trading pair, e.g. BTCUSDT.")
@click.option("--side",       required=True,  type=click.Choice(["BUY", "SELL"], case_sensitive=False), help="Order side.")
@click.option("--type",       "order_type",
              required=True,
              type=click.Choice(["MARKET", "LIMIT", "STOP_MARKET"], case_sensitive=False),
              help="Order type.")
@click.option("--quantity",   required=True,  type=float,  help="Contract quantity.")
@click.option("--price",      default=None,   type=float,  help="Limit price (required for LIMIT).")
@click.option("--stop-price", default=None,   type=float,  help="Trigger price (required for STOP_MARKET).")
@pass_ctx
def place_order(
    ctx: BotContext,
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: float | None,
    stop_price: float | None,
) -> None:
    """Place a MARKET, LIMIT, or STOP_MARKET futures order."""

    logger = ctx.logger

    # ── Print request summary ─────────────────────────────────────────────────
    click.echo("\n" + "─" * 54)
    click.echo("  ORDER REQUEST SUMMARY")
    click.echo("─" * 54)
    click.echo(f"  Symbol     : {symbol.upper()}")
    click.echo(f"  Side       : {side.upper()}")
    click.echo(f"  Type       : {order_type.upper()}")
    click.echo(f"  Quantity   : {quantity}")
    if price:
        click.echo(f"  Price      : {price}")
    if stop_price:
        click.echo(f"  Stop Price : {stop_price}")
    click.echo("─" * 54 + "\n")

    # ── Validate inputs ───────────────────────────────────────────────────────
    try:
        params = validate_order_params(
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stop_price=stop_price,
        )
    except ValueError as exc:
        logger.error("Validation error: %s", exc)
        click.secho(f"\n✖  Validation Error: {exc}\n", fg="red", bold=True)
        sys.exit(1)

    # ── Dispatch order ────────────────────────────────────────────────────────
    try:
        response = ctx.manager.dispatch(params)
    except BinanceAPIError as exc:
        logger.error("API error | code=%s | msg=%s", exc.code, exc.message)
        click.secho(f"\n✖  Binance API Error [{exc.code}]: {exc.message}\n", fg="red", bold=True)
        sys.exit(1)
    except NetworkError as exc:
        logger.error("Network error: %s", exc)
        click.secho(f"\n✖  Network Error: {exc}\n", fg="red", bold=True)
        sys.exit(1)
    except Exception as exc:
        logger.exception("Unexpected error: %s", exc)
        click.secho(f"\n✖  Unexpected Error: {exc}\n", fg="red", bold=True)
        sys.exit(1)

    # ── Print response ────────────────────────────────────────────────────────
    click.echo(OrderManager.format_response(response))
    click.secho(
        f"\n✔  Order placed successfully! Order ID: {response.get('orderId')}\n",
        fg="green",
        bold=True,
    )


# ── account-info command ──────────────────────────────────────────────────────

@cli.command("account-info")
@pass_ctx
def account_info(ctx: BotContext) -> None:
    """Display futures account balances and summary."""
    logger = ctx.logger
    try:
        info = ctx.client.get_account_info()
        logger.info("Account info retrieved successfully.")
    except (BinanceAPIError, NetworkError) as exc:
        logger.error("Failed to fetch account info: %s", exc)
        click.secho(f"\n✖  Error: {exc}\n", fg="red", bold=True)
        sys.exit(1)

    total_wallet  = info.get("totalWalletBalance",    "N/A")
    total_unrealised = info.get("totalUnrealizedProfit", "N/A")
    total_margin  = info.get("totalMarginBalance",    "N/A")
    available_bal = info.get("availableBalance",      "N/A")

    click.echo("\n" + "─" * 50)
    click.echo("  ACCOUNT SUMMARY")
    click.echo("─" * 50)
    click.echo(f"  Total Wallet Balance   : {total_wallet} USDT")
    click.echo(f"  Total Margin Balance   : {total_margin} USDT")
    click.echo(f"  Available Balance      : {available_bal} USDT")
    click.echo(f"  Unrealised PnL         : {total_unrealised} USDT")
    click.echo("─" * 50)

    assets = [a for a in info.get("assets", []) if float(a.get("walletBalance", 0)) > 0]
    if assets:
        click.echo("\n  Non-zero Asset Balances:")
        for asset in assets:
            click.echo(
                f"    {asset['asset']:<6}  wallet={asset['walletBalance']}  "
                f"available={asset['availableBalance']}"
            )
    click.echo()


# ── ping command ──────────────────────────────────────────────────────────────

@cli.command("ping")
@pass_ctx
def ping(ctx: BotContext) -> None:
    """Verify connectivity to the Binance Futures Testnet."""
    if ctx.client.ping():
        click.secho("\n✔  Testnet is reachable!\n", fg="green", bold=True)
    else:
        click.secho("\n✖  Testnet unreachable. Check your connection.\n", fg="red", bold=True)
        sys.exit(1)


# ── open-orders command ───────────────────────────────────────────────────────

@cli.command("open-orders")
@click.option("--symbol", default=None, help="Filter open orders by symbol (e.g. BTCUSDT).")
@pass_ctx
def open_orders(ctx: BotContext, symbol: str | None) -> None:
    """List all open orders (optionally filtered by symbol)."""
    logger = ctx.logger
    try:
        orders = ctx.client.get_open_orders(symbol=symbol)
        logger.info("Retrieved %d open order(s).", len(orders))
    except (BinanceAPIError, NetworkError) as exc:
        logger.error("Failed to fetch open orders: %s", exc)
        click.secho(f"\n✖  Error: {exc}\n", fg="red", bold=True)
        sys.exit(1)

    if not orders:
        click.echo("\n  No open orders found.\n")
        return

    click.echo(f"\n  Open Orders ({len(orders)}):\n")
    for o in orders:
        click.echo(
            f"  [{o['orderId']}] {o['symbol']} | {o['side']} {o['type']} "
            f"| qty={o['origQty']} | price={o.get('price','N/A')} | status={o['status']}"
        )
    click.echo()


# ── price command ─────────────────────────────────────────────────────────────

@cli.command("price")
@click.argument("symbol")
@pass_ctx
def price(ctx: BotContext, symbol: str) -> None:
    """Fetch the current mark price for SYMBOL (e.g. BTCUSDT)."""
    logger = ctx.logger
    try:
        data = ctx.client.get_symbol_price(symbol.upper())
        logger.info("Price for %s: %s", symbol.upper(), data.get("price"))
    except (BinanceAPIError, NetworkError) as exc:
        logger.error("Failed to fetch price: %s", exc)
        click.secho(f"\n✖  Error: {exc}\n", fg="red", bold=True)
        sys.exit(1)

    click.echo(f"\n  {data['symbol']}  →  {data['price']} USDT\n")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli()
