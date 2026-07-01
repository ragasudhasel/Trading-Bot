# trading_bot/bot/client.py
"""
Binance Futures Testnet REST API client.

Responsibilities
----------------
- Manage HMAC-SHA256 request signing.
- Send authenticated GET / POST requests.
- Log full request/response payloads at DEBUG level.
- Raise BinanceAPIError for non-2xx responses.
- Raise NetworkError for connectivity failures.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
from typing import Any, Optional
from urllib.parse import urlencode

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger("trading_bot.client")

# ── Custom exceptions ─────────────────────────────────────────────────────────

class BinanceAPIError(Exception):
    """Raised when the Binance API returns a non-2xx response or an error body."""

    def __init__(self, status_code: int, code: int, message: str) -> None:
        self.status_code = status_code
        self.code        = code
        self.message     = message
        super().__init__(f"[HTTP {status_code}] Binance error {code}: {message}")


class NetworkError(Exception):
    """Raised on connection timeouts, DNS failures, or other transport errors."""


# ── Client ────────────────────────────────────────────────────────────────────

class BinanceClient:
    """
    Thin wrapper around the Binance Futures Testnet REST API.

    Parameters
    ----------
    api_key    : Testnet API key.
    api_secret : Testnet API secret.
    base_url   : Testnet base URL (default: https://testnet.binancefuture.com).
    timeout    : Per-request timeout in seconds.
    """

    BASE_URL = "https://testnet.binancefuture.com"

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = BASE_URL,
        timeout: int = 10,
    ) -> None:
        self._api_key    = api_key
        self._api_secret = api_secret
        self._base_url   = base_url.rstrip("/")
        self._timeout    = timeout
        self._session    = self._build_session()
        logger.debug("BinanceClient initialised with base_url=%s", self._base_url)

    # ── Session with retry ────────────────────────────────────────────────────

    @staticmethod
    def _build_session() -> requests.Session:
        session = requests.Session()
        retry = Retry(
            total=3,
            backoff_factor=0.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST", "DELETE"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        return session

    # ── Signing ───────────────────────────────────────────────────────────────

    def _sign(self, params: dict) -> dict:
        """Add timestamp + HMAC-SHA256 signature to params dict (in-place)."""
        params["timestamp"] = int(time.time() * 1000)
        query_string        = urlencode(params)
        signature = hmac.new(
            self._api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        params["signature"] = signature
        return params

    # ── HTTP helpers ──────────────────────────────────────────────────────────

    def _headers(self) -> dict:
        return {"X-MBX-APIKEY": self._api_key}

    def _handle_response(self, response: requests.Response) -> Any:
        """Parse response JSON and raise BinanceAPIError on API-level errors."""
        logger.debug(
            "Response | status=%s | body=%s",
            response.status_code,
            response.text[:2000],
        )
        try:
            data = response.json()
        except ValueError:
            response.raise_for_status()
            return response.text

        if isinstance(data, dict) and "code" in data and data["code"] < 0:
            raise BinanceAPIError(
                status_code=response.status_code,
                code=data["code"],
                message=data.get("msg", "Unknown error"),
            )

        response.raise_for_status()
        return data

    def _get(self, endpoint: str, params: Optional[dict] = None, signed: bool = True) -> Any:
        params = params or {}
        if signed:
            params = self._sign(params)

        url = f"{self._base_url}{endpoint}"
        logger.debug("GET %s | params=%s", url, {k: v for k, v in params.items() if k != "signature"})

        try:
            resp = self._session.get(url, params=params, headers=self._headers(), timeout=self._timeout)
        except requests.exceptions.ConnectionError as exc:
            raise NetworkError(f"Connection failed: {exc}") from exc
        except requests.exceptions.Timeout as exc:
            raise NetworkError(f"Request timed out after {self._timeout}s: {exc}") from exc

        return self._handle_response(resp)

    def _post(self, endpoint: str, params: Optional[dict] = None, signed: bool = True) -> Any:
        params = params or {}
        if signed:
            params = self._sign(params)

        url = f"{self._base_url}{endpoint}"
        logger.debug("POST %s | params=%s", url, {k: v for k, v in params.items() if k != "signature"})

        try:
            resp = self._session.post(url, params=params, headers=self._headers(), timeout=self._timeout)
        except requests.exceptions.ConnectionError as exc:
            raise NetworkError(f"Connection failed: {exc}") from exc
        except requests.exceptions.Timeout as exc:
            raise NetworkError(f"Request timed out after {self._timeout}s: {exc}") from exc

        return self._handle_response(resp)

    # ── Public API methods ────────────────────────────────────────────────────

    def ping(self) -> bool:
        """Return True if the testnet is reachable."""
        try:
            self._get("/fapi/v1/ping", signed=False)
            logger.info("Ping successful – testnet is reachable.")
            return True
        except (NetworkError, BinanceAPIError) as exc:
            logger.error("Ping failed: %s", exc)
            return False

    def get_server_time(self) -> int:
        """Return server time in milliseconds."""
        data = self._get("/fapi/v1/time", signed=False)
        return data["serverTime"]

    def get_account_info(self) -> dict:
        """Fetch futures account information (balances, positions)."""
        return self._get("/fapi/v2/account")

    def get_exchange_info(self, symbol: Optional[str] = None) -> dict:
        """Fetch exchange trading rules and symbol info."""
        params = {"symbol": symbol} if symbol else {}
        return self._get("/fapi/v1/exchangeInfo", params=params, signed=False)

    def get_symbol_price(self, symbol: str) -> dict:
        """Fetch current mark price for a symbol."""
        return self._get("/fapi/v1/ticker/price", params={"symbol": symbol}, signed=False)

    def place_order(self, **kwargs) -> dict:
        """
        Submit a new futures order.

        Expected keyword arguments (passed by OrderManager):
        symbol, side, type, quantity, price (opt), stopPrice (opt),
        timeInForce (opt), positionSide (opt).
        """
        params = {k: v for k, v in kwargs.items() if v is not None}
        logger.info("Placing order | params=%s", {k: v for k, v in params.items()})
        return self._post("/fapi/v1/order", params=params)

    def get_order(self, symbol: str, order_id: int) -> dict:
        """Query the status of an existing order."""
        return self._get("/fapi/v1/order", params={"symbol": symbol, "orderId": order_id})

    def cancel_order(self, symbol: str, order_id: int) -> dict:
        """Cancel an open order."""
        params = {"symbol": symbol, "orderId": order_id}
        params = self._sign(params)
        url = f"{self._base_url}/fapi/v1/order"
        try:
            resp = self._session.delete(url, params=params, headers=self._headers(), timeout=self._timeout)
        except requests.exceptions.ConnectionError as exc:
            raise NetworkError(f"Connection failed: {exc}") from exc
        return self._handle_response(resp)

    def get_open_orders(self, symbol: Optional[str] = None) -> list:
        """List all open orders (optionally filtered by symbol)."""
        params = {"symbol": symbol} if symbol else {}
        return self._get("/fapi/v1/openOrders", params=params)
