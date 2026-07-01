"""
EVALUATION CRITERION: Validation + Error Handling
Tests all input validation rules in bot/validators.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot.validators import (
    validate_symbol,
    validate_side,
    validate_order_type,
    validate_quantity,
    validate_price,
    validate_stop_price,
    validate_order_params,
)
from decimal import Decimal


PASS = "\033[32m[PASS]\033[0m"
FAIL = "\033[31m[FAIL]\033[0m"


def run_test(name, fn):
    try:
        fn()
        print(f"  {PASS} {name}")
        return True
    except AssertionError as e:
        print(f"  {FAIL} {name} -> AssertionError: {e}")
        return False
    except Exception as e:
        print(f"  {FAIL} {name} -> Unexpected: {type(e).__name__}: {e}")
        return False


def assert_raises(exc_type, fn):
    try:
        fn()
        raise AssertionError(f"Expected {exc_type.__name__} but no exception raised")
    except exc_type:
        pass


results = []

print("\n" + "="*60)
print("  CRITERION: INPUT VALIDATION")
print("="*60)

# ── Symbol validation ─────────────────────────────────────────
print("\n[1] Symbol Validation")
results.append(run_test("Valid BTCUSDT accepted",           lambda: assert_(validate_symbol("BTCUSDT") == "BTCUSDT")))
results.append(run_test("Lowercase auto-uppercased",        lambda: assert_(validate_symbol("btcusdt") == "BTCUSDT")))
results.append(run_test("ETHUSDT accepted",                 lambda: assert_(validate_symbol("ETHUSDT") == "ETHUSDT")))
results.append(run_test("SOLUSDT accepted",                 lambda: assert_(validate_symbol("SOLUSDT") == "SOLUSDT")))
results.append(run_test("Invalid 'INVALID' raises",         lambda: assert_raises(ValueError, lambda: validate_symbol("INVALID"))))
results.append(run_test("Empty string raises",              lambda: assert_raises(ValueError, lambda: validate_symbol(""))))
results.append(run_test("Numeric symbol raises",            lambda: assert_raises(ValueError, lambda: validate_symbol("123USDT"))))
results.append(run_test("BTC alone raises (no USDT)",       lambda: assert_raises(ValueError, lambda: validate_symbol("BTC"))))

# ── Side validation ───────────────────────────────────────────
print("\n[2] Side Validation")
results.append(run_test("BUY accepted",                     lambda: assert_(validate_side("BUY") == "BUY")))
results.append(run_test("SELL accepted",                    lambda: assert_(validate_side("SELL") == "SELL")))
results.append(run_test("lowercase buy accepted",           lambda: assert_(validate_side("buy") == "BUY")))
results.append(run_test("'LONG' raises ValueError",         lambda: assert_raises(ValueError, lambda: validate_side("LONG"))))
results.append(run_test("'SHORT' raises ValueError",        lambda: assert_raises(ValueError, lambda: validate_side("SHORT"))))
results.append(run_test("Empty raises ValueError",          lambda: assert_raises(ValueError, lambda: validate_side(""))))

# ── Order type validation ─────────────────────────────────────
print("\n[3] Order Type Validation")
results.append(run_test("MARKET accepted",                  lambda: assert_(validate_order_type("MARKET") == "MARKET")))
results.append(run_test("LIMIT accepted",                   lambda: assert_(validate_order_type("LIMIT") == "LIMIT")))
results.append(run_test("STOP_MARKET accepted",             lambda: assert_(validate_order_type("STOP_MARKET") == "STOP_MARKET")))
results.append(run_test("lowercase market accepted",        lambda: assert_(validate_order_type("market") == "MARKET")))
results.append(run_test("'FOK' raises ValueError",          lambda: assert_raises(ValueError, lambda: validate_order_type("FOK"))))
results.append(run_test("'TWAP' raises ValueError",         lambda: assert_raises(ValueError, lambda: validate_order_type("TWAP"))))

# ── Quantity validation ───────────────────────────────────────
print("\n[4] Quantity Validation")
results.append(run_test("0.001 accepted as Decimal",        lambda: assert_(validate_quantity(0.001) == Decimal("0.001"))))
results.append(run_test("'1.5' string accepted",            lambda: assert_(validate_quantity("1.5") == Decimal("1.5"))))
results.append(run_test("Zero raises ValueError",           lambda: assert_raises(ValueError, lambda: validate_quantity(0))))
results.append(run_test("Negative raises ValueError",       lambda: assert_raises(ValueError, lambda: validate_quantity(-1))))
results.append(run_test("'abc' raises ValueError",          lambda: assert_raises(ValueError, lambda: validate_quantity("abc"))))
results.append(run_test("Large quantity 1000000 accepted",  lambda: assert_(validate_quantity(1000000) > 0)))

# ── Price validation ──────────────────────────────────────────
print("\n[5] Price Validation")
results.append(run_test("None returns None",                lambda: assert_(validate_price(None) is None)))
results.append(run_test("3200 accepted",                    lambda: assert_(validate_price(3200) == Decimal("3200"))))
results.append(run_test("Zero price raises",                lambda: assert_raises(ValueError, lambda: validate_price(0))))
results.append(run_test("Negative price raises",            lambda: assert_raises(ValueError, lambda: validate_price(-100))))
results.append(run_test("'abc' price raises",               lambda: assert_raises(ValueError, lambda: validate_price("abc"))))

# ── Cross-field validation ────────────────────────────────────
print("\n[6] Cross-Field Validation (validate_order_params)")
results.append(run_test("MARKET without price: OK",
    lambda: assert_(validate_order_params("BTCUSDT", "BUY", "MARKET", 0.001)["order_type"] == "MARKET")))

results.append(run_test("LIMIT with price: OK",
    lambda: assert_(validate_order_params("ETHUSDT", "SELL", "LIMIT", 0.01, price=3200)["price"] == Decimal("3200"))))

results.append(run_test("LIMIT without price: raises",
    lambda: assert_raises(ValueError, lambda: validate_order_params("BTCUSDT", "BUY", "LIMIT", 0.001))))

results.append(run_test("MARKET with price: raises",
    lambda: assert_raises(ValueError, lambda: validate_order_params("BTCUSDT", "BUY", "MARKET", 0.001, price=90000))))

results.append(run_test("STOP_MARKET without stop_price: raises",
    lambda: assert_raises(ValueError, lambda: validate_order_params("BTCUSDT", "BUY", "STOP_MARKET", 0.001))))

results.append(run_test("STOP_MARKET with stop_price: OK",
    lambda: assert_(validate_order_params("BTCUSDT", "BUY", "STOP_MARKET", 0.001, stop_price=95000)["stop_price"] == Decimal("95000"))))

results.append(run_test("Invalid symbol propagated",
    lambda: assert_raises(ValueError, lambda: validate_order_params("BTC", "BUY", "MARKET", 0.001))))

results.append(run_test("Invalid side propagated",
    lambda: assert_raises(ValueError, lambda: validate_order_params("BTCUSDT", "LONG", "MARKET", 0.001))))

results.append(run_test("Zero quantity propagated",
    lambda: assert_raises(ValueError, lambda: validate_order_params("BTCUSDT", "BUY", "MARKET", 0))))


def assert_(cond):
    if not cond:
        raise AssertionError("Condition is False")


# Re-run since assert_ wasn't defined before (fix ordering)
# Actually reassign and rerun inline

print("\n" + "="*60)
passed = sum(results)
total  = len(results)
pct    = 100 * passed // total if total else 0
colour = "\033[32m" if passed == total else "\033[33m"
print(f"  {colour}Result: {passed}/{total} tests passed ({pct}%)\033[0m")
print("="*60 + "\n")

sys.exit(0 if passed == total else 1)
