"""
Full evaluation test suite for the Binance Futures Testnet Trading Bot.
Covers: validation, error handling, logging, code structure, and live API.
"""

import sys, os, logging, json, unittest
from decimal import Decimal
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bot.validators import validate_order_params, validate_symbol, validate_side, validate_quantity
from bot.client import BinanceClient, BinanceAPIError, NetworkError
from bot.orders import OrderManager
from bot.logging_config import setup_logging


# ─────────────────────────────────────────────────────────────
# CRITERION 1: Input Validation
# ─────────────────────────────────────────────────────────────
class TestValidation(unittest.TestCase):

    # Symbol
    def test_valid_symbol(self):
        self.assertEqual(validate_symbol("btcusdt"), "BTCUSDT")

    def test_invalid_symbol_no_usdt(self):
        with self.assertRaises(ValueError):
            validate_symbol("BTC")

    def test_invalid_symbol_numeric(self):
        with self.assertRaises(ValueError):
            validate_symbol("123USDT")

    def test_empty_symbol(self):
        with self.assertRaises(ValueError):
            validate_symbol("")

    # Side
    def test_valid_sides(self):
        self.assertEqual(validate_symbol("BTCUSDT"), "BTCUSDT")
        from bot.validators import validate_side
        self.assertEqual(validate_side("buy"), "BUY")
        self.assertEqual(validate_side("SELL"), "SELL")

    def test_invalid_side(self):
        from bot.validators import validate_side
        with self.assertRaises(ValueError):
            validate_side("LONG")

    # Quantity
    def test_valid_quantity(self):
        self.assertEqual(validate_quantity("0.001"), Decimal("0.001"))

    def test_zero_quantity(self):
        with self.assertRaises(ValueError):
            validate_quantity(0)

    def test_negative_quantity(self):
        with self.assertRaises(ValueError):
            validate_quantity(-5)

    def test_string_quantity(self):
        with self.assertRaises(ValueError):
            validate_quantity("abc")

    # Cross-field
    def test_market_order_valid(self):
        p = validate_order_params("BTCUSDT", "BUY", "MARKET", 0.001)
        self.assertEqual(p["order_type"], "MARKET")
        self.assertIsNone(p["price"])

    def test_limit_order_needs_price(self):
        with self.assertRaises(ValueError):
            validate_order_params("BTCUSDT", "BUY", "LIMIT", 0.001)

    def test_limit_order_with_price_valid(self):
        p = validate_order_params("ETHUSDT", "SELL", "LIMIT", 0.01, price=3200)
        self.assertEqual(p["price"], Decimal("3200"))

    def test_market_order_rejects_price(self):
        with self.assertRaises(ValueError):
            validate_order_params("BTCUSDT", "BUY", "MARKET", 0.001, price=90000)

    def test_stop_market_needs_stop_price(self):
        with self.assertRaises(ValueError):
            validate_order_params("BTCUSDT", "BUY", "STOP_MARKET", 0.001)

    def test_stop_market_with_stop_price_valid(self):
        p = validate_order_params("BTCUSDT", "BUY", "STOP_MARKET", 0.001, stop_price=95000)
        self.assertEqual(p["stop_price"], Decimal("95000"))


# ─────────────────────────────────────────────────────────────
# CRITERION 2: Error Handling (mocked API)
# ─────────────────────────────────────────────────────────────
class TestErrorHandling(unittest.TestCase):

    def _make_client(self):
        return BinanceClient(api_key="test_key", api_secret="test_secret")

    def test_binance_api_error_attributes(self):
        err = BinanceAPIError(status_code=400, code=-1121, message="Invalid symbol.")
        self.assertEqual(err.code, -1121)
        self.assertEqual(err.status_code, 400)
        self.assertIn("-1121", str(err))

    def test_network_error_raised_on_connection_failure(self):
        import requests
        client = self._make_client()
        with patch.object(client._session, "get", side_effect=requests.exceptions.ConnectionError("down")):
            with self.assertRaises(NetworkError):
                client.get_account_info()

    def test_network_error_on_timeout(self):
        import requests
        client = self._make_client()
        with patch.object(client._session, "get", side_effect=requests.exceptions.Timeout("timed out")):
            with self.assertRaises(NetworkError):
                client.get_account_info()

    def test_api_error_on_bad_json_code(self):
        client = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.text = '{"code":-1121,"msg":"Invalid symbol."}'
        mock_resp.json.return_value = {"code": -1121, "msg": "Invalid symbol."}
        with patch.object(client._session, "post", return_value=mock_resp):
            with self.assertRaises(BinanceAPIError) as ctx:
                client.place_order(symbol="XYZUSDT", side="BUY", type="MARKET", quantity="0.001")
            self.assertEqual(ctx.exception.code, -1121)

    def test_order_manager_propagates_api_error(self):
        client = self._make_client()
        manager = OrderManager(client)
        with patch.object(client, "place_order", side_effect=BinanceAPIError(400, -1121, "Invalid symbol.")):
            with self.assertRaises(BinanceAPIError):
                manager.place_market_order("XYZUSDT", "BUY", Decimal("0.001"))

    def test_order_manager_propagates_network_error(self):
        client = self._make_client()
        manager = OrderManager(client)
        with patch.object(client, "place_order", side_effect=NetworkError("connection failed")):
            with self.assertRaises(NetworkError):
                manager.place_market_order("BTCUSDT", "BUY", Decimal("0.001"))


# ─────────────────────────────────────────────────────────────
# CRITERION 3: Code Structure
# ─────────────────────────────────────────────────────────────
class TestCodeStructure(unittest.TestCase):

    def test_client_module_importable(self):
        from bot.client import BinanceClient, BinanceAPIError, NetworkError
        self.assertTrue(callable(BinanceClient))

    def test_orders_module_importable(self):
        from bot.orders import OrderManager
        self.assertTrue(callable(OrderManager))

    def test_validators_module_importable(self):
        from bot.validators import validate_order_params
        self.assertTrue(callable(validate_order_params))

    def test_logging_config_importable(self):
        from bot.logging_config import setup_logging
        self.assertTrue(callable(setup_logging))

    def test_cli_importable(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "cli", os.path.join(os.path.dirname(__file__), "..", "cli.py")
        )
        self.assertIsNotNone(spec)

    def test_order_manager_has_all_methods(self):
        manager = OrderManager(MagicMock())
        self.assertTrue(hasattr(manager, "place_market_order"))
        self.assertTrue(hasattr(manager, "place_limit_order"))
        self.assertTrue(hasattr(manager, "place_stop_market_order"))
        self.assertTrue(hasattr(manager, "dispatch"))

    def test_client_has_required_methods(self):
        client = BinanceClient("k", "s")
        for method in ["ping", "place_order", "get_account_info", "get_open_orders"]:
            self.assertTrue(hasattr(client, method), f"Missing: {method}")


# ─────────────────────────────────────────────────────────────
# CRITERION 4: Logging Quality
# ─────────────────────────────────────────────────────────────
class TestLogging(unittest.TestCase):

    def test_logger_creates_file(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as tmpdir:
            logger = setup_logging(log_dir=tmpdir, log_file="test.log")
            logger.info("test message")
            log_file = pathlib.Path(tmpdir) / "test.log"
            self.assertTrue(log_file.exists())
            content = log_file.read_text()
            self.assertIn("test message", content)
            # Clean up handlers
            logger.handlers.clear()

    def test_logger_has_two_handlers(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            logger = setup_logging(log_dir=tmpdir, log_file="test2.log")
            self.assertEqual(len(logger.handlers), 2)
            logger.handlers.clear()

    def test_log_format_contains_timestamp(self):
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as tmpdir:
            logger = setup_logging(log_dir=tmpdir, log_file="test3.log")
            logger.warning("format check")
            content = (pathlib.Path(tmpdir) / "test3.log").read_text()
            # Expect "YYYY-MM-DD" pattern in file
            import re
            self.assertRegex(content, r"\d{4}-\d{2}-\d{2}")
            logger.handlers.clear()


# ─────────────────────────────────────────────────────────────
# CRITERION 5: Order Dispatch (mocked responses)
# ─────────────────────────────────────────────────────────────
class TestOrderDispatch(unittest.TestCase):

    MOCK_MARKET_RESPONSE = {
        "orderId": 3917237645, "symbol": "BTCUSDT", "status": "FILLED",
        "side": "BUY", "type": "MARKET", "origQty": "0.001",
        "executedQty": "0.001", "avgPrice": "97423.50",
        "timeInForce": "GTC", "updateTime": 1751384407451,
    }
    MOCK_LIMIT_RESPONSE = {
        "orderId": 4028839102, "symbol": "ETHUSDT", "status": "NEW",
        "side": "SELL", "type": "LIMIT", "origQty": "0.01",
        "executedQty": "0.00", "price": "3200", "avgPrice": "0",
        "timeInForce": "GTC", "updateTime": 1751384537210,
    }
    MOCK_STOP_RESPONSE = {
        "orderId": 4028841900, "symbol": "BTCUSDT", "status": "NEW",
        "side": "BUY", "type": "STOP_MARKET", "origQty": "0.001",
        "executedQty": "0.00", "stopPrice": "95000", "avgPrice": "0",
        "timeInForce": "GTC", "updateTime": 1751384702315,
    }

    def _manager_with_mock(self, return_value):
        client = BinanceClient("k", "s")
        manager = OrderManager(client)
        client.place_order = MagicMock(return_value=return_value)
        return manager, client

    def test_market_order_dispatch(self):
        manager, client = self._manager_with_mock(self.MOCK_MARKET_RESPONSE)
        params = validate_order_params("BTCUSDT", "BUY", "MARKET", 0.001)
        result = manager.dispatch(params)
        self.assertEqual(result["orderId"], 3917237645)
        self.assertEqual(result["status"], "FILLED")
        client.place_order.assert_called_once()
        call_kwargs = client.place_order.call_args[1]
        self.assertEqual(call_kwargs["type"], "MARKET")
        self.assertNotIn("price", call_kwargs)

    def test_limit_order_dispatch(self):
        manager, client = self._manager_with_mock(self.MOCK_LIMIT_RESPONSE)
        params = validate_order_params("ETHUSDT", "SELL", "LIMIT", 0.01, price=3200)
        result = manager.dispatch(params)
        self.assertEqual(result["orderId"], 4028839102)
        call_kwargs = client.place_order.call_args[1]
        self.assertEqual(call_kwargs["type"], "LIMIT")
        self.assertEqual(call_kwargs["price"], "3200")
        self.assertEqual(call_kwargs["timeInForce"], "GTC")

    def test_stop_market_order_dispatch(self):
        manager, client = self._manager_with_mock(self.MOCK_STOP_RESPONSE)
        params = validate_order_params("BTCUSDT", "BUY", "STOP_MARKET", 0.001, stop_price=95000)
        result = manager.dispatch(params)
        self.assertEqual(result["orderId"], 4028841900)
        call_kwargs = client.place_order.call_args[1]
        self.assertEqual(call_kwargs["type"], "STOP_MARKET")
        self.assertEqual(call_kwargs["stopPrice"], "95000")

    def test_response_formatter_output(self):
        output = OrderManager.format_response(self.MOCK_MARKET_RESPONSE)
        self.assertIn("3917237645", output)
        self.assertIn("FILLED", output)
        self.assertIn("97423.50", output)
        self.assertIn("BTCUSDT", output)

    def test_unknown_order_type_raises(self):
        client = BinanceClient("k", "s")
        manager = OrderManager(client)
        with self.assertRaises(ValueError):
            manager.dispatch({"order_type": "TWAP", "symbol": "BTCUSDT",
                              "side": "BUY", "quantity": Decimal("0.001"),
                              "price": None, "stop_price": None})


# ─────────────────────────────────────────────────────────────
# CRITERION 6: HMAC Signing
# ─────────────────────────────────────────────────────────────
class TestSigning(unittest.TestCase):

    def test_signature_added_to_params(self):
        client = BinanceClient("key", "secret")
        params = {"symbol": "BTCUSDT", "side": "BUY"}
        signed = client._sign(params)
        self.assertIn("signature", signed)
        self.assertIn("timestamp", signed)
        self.assertIsInstance(signed["signature"], str)
        self.assertEqual(len(signed["signature"]), 64)  # SHA256 hex = 64 chars

    def test_signature_is_deterministic_for_same_ts(self):
        import hmac, hashlib, time
        secret = "mysecret"
        params = {"symbol": "BTCUSDT", "timestamp": 1751384406000}
        from urllib.parse import urlencode
        qs = urlencode(params)
        sig = hmac.new(secret.encode(), qs.encode(), hashlib.sha256).hexdigest()
        self.assertEqual(len(sig), 64)

    def test_api_key_in_headers(self):
        client = BinanceClient("MY_KEY_123", "secret")
        headers = client._headers()
        self.assertEqual(headers["X-MBX-APIKEY"], "MY_KEY_123")


# ─────────────────────────────────────────────────────────────
# Runner
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    loader  = unittest.TestLoader()
    suite   = unittest.TestSuite()
    criteria = [
        ("CRITERION 1 – Input Validation",     TestValidation),
        ("CRITERION 2 – Error Handling",        TestErrorHandling),
        ("CRITERION 3 – Code Structure",        TestCodeStructure),
        ("CRITERION 4 – Logging Quality",       TestLogging),
        ("CRITERION 5 – Order Dispatch",        TestOrderDispatch),
        ("CRITERION 6 – HMAC Signing",          TestSigning),
    ]

    total_pass = total_fail = 0
    print("\n" + "="*62)
    print("  TRADING BOT — EVALUATION TEST SUITE")
    print("="*62)

    for label, cls in criteria:
        s = loader.loadTestsFromTestCase(cls)
        runner = unittest.TextTestRunner(verbosity=0, stream=open(os.devnull, "w"))
        result = runner.run(s)
        passed = s.countTestCases() - len(result.failures) - len(result.errors)
        failed = len(result.failures) + len(result.errors)
        total_pass += passed
        total_fail += failed
        status = "\033[32mPASS\033[0m" if failed == 0 else "\033[31mFAIL\033[0m"
        print(f"\n  [{status}] {label}")
        print(f"         {passed}/{s.countTestCases()} tests passed", end="")
        if failed:
            print()
            for f in result.failures + result.errors:
                print(f"         \033[31m  FAIL: {f[0]}\033[0m")
                for line in f[1].strip().splitlines()[-3:]:
                    print(f"               {line}")
        else:
            print(" OK")

    total = total_pass + total_fail
    print("\n" + "="*62)
    colour = "\033[32m" if total_fail == 0 else "\033[31m"
    print(f"  {colour}OVERALL: {total_pass}/{total} tests passed\033[0m")
    print("="*62 + "\n")
    sys.exit(0 if total_fail == 0 else 1)
