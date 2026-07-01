# trading_bot/bot/__init__.py
"""
Binance Futures Testnet Trading Bot
Core package exposing the client, order, and validator modules.
"""

from .client import BinanceClient
from .orders import OrderManager
from .validators import validate_order_params
from .twap import TWAPExecutor

__all__ = ["BinanceClient", "OrderManager", "validate_order_params", "TWAPExecutor"]
