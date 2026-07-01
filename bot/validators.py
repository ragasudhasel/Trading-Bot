# trading_bot/bot/validators.py
"""
Input validation layer.
All validation errors raise ValueError with a descriptive message.
"""

from __future__ import annotations
import re
from decimal import Decimal, InvalidOperation
from typing import Optional


# ── Constants ─────────────────────────────────────────────────────────────────
VALID_SIDES       = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET"}
SYMBOL_RE         = re.compile(r"^[A-Z]{2,12}USDT$")


# ── Public helpers ─────────────────────────────────────────────────────────────

def validate_symbol(symbol: str) -> str:
    """Return uppercased symbol if valid, else raise ValueError."""
    s = symbol.strip().upper()
    if not SYMBOL_RE.match(s):
        raise ValueError(
            f"Invalid symbol '{symbol}'. Must match pattern like BTCUSDT, ETHUSDT."
        )
    return s


def validate_side(side: str) -> str:
    """Return uppercased side if BUY or SELL, else raise ValueError."""
    s = side.strip().upper()
    if s not in VALID_SIDES:
        raise ValueError(f"Invalid side '{side}'. Must be one of: {VALID_SIDES}.")
    return s


def validate_order_type(order_type: str) -> str:
    """Return uppercased order type if valid, else raise ValueError."""
    ot = order_type.strip().upper()
    if ot not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Invalid order type '{order_type}'. Must be one of: {VALID_ORDER_TYPES}."
        )
    return ot


def validate_quantity(quantity: str | float) -> Decimal:
    """Return Decimal quantity if > 0, else raise ValueError."""
    try:
        q = Decimal(str(quantity))
    except InvalidOperation:
        raise ValueError(f"Invalid quantity '{quantity}'. Must be a positive number.")
    if q <= 0:
        raise ValueError(f"Quantity must be greater than zero, got {quantity}.")
    return q


def validate_price(price: str | float | None) -> Optional[Decimal]:
    """Return Decimal price if provided and > 0, else raise ValueError."""
    if price is None:
        return None
    try:
        p = Decimal(str(price))
    except InvalidOperation:
        raise ValueError(f"Invalid price '{price}'. Must be a positive number.")
    if p <= 0:
        raise ValueError(f"Price must be greater than zero, got {price}.")
    return p


def validate_stop_price(stop_price: str | float | None) -> Optional[Decimal]:
    """Return Decimal stop price if provided and > 0."""
    if stop_price is None:
        return None
    try:
        sp = Decimal(str(stop_price))
    except InvalidOperation:
        raise ValueError(f"Invalid stop price '{stop_price}'. Must be a positive number.")
    if sp <= 0:
        raise ValueError(f"Stop price must be greater than zero, got {stop_price}.")
    return sp


def validate_order_params(
    symbol: str,
    side: str,
    order_type: str,
    quantity: str | float,
    price: str | float | None = None,
    stop_price: str | float | None = None,
) -> dict:
    """
    Run all validations and return a clean, typed parameter dictionary.

    Returns
    -------
    dict with keys: symbol, side, order_type, quantity, price, stop_price
    """
    validated_symbol     = validate_symbol(symbol)
    validated_side       = validate_side(side)
    validated_order_type = validate_order_type(order_type)
    validated_quantity   = validate_quantity(quantity)
    validated_price      = validate_price(price)
    validated_stop_price = validate_stop_price(stop_price)

    # Semantic cross-field validation
    if validated_order_type == "LIMIT" and validated_price is None:
        raise ValueError("Price is required for LIMIT orders.")
    if validated_order_type == "STOP_MARKET" and validated_stop_price is None:
        raise ValueError("Stop price (--stop-price) is required for STOP_MARKET orders.")
    if validated_order_type == "MARKET" and validated_price is not None:
        raise ValueError("Price must not be provided for MARKET orders.")

    return {
        "symbol":     validated_symbol,
        "side":       validated_side,
        "order_type": validated_order_type,
        "quantity":   validated_quantity,
        "price":      validated_price,
        "stop_price": validated_stop_price,
    }
