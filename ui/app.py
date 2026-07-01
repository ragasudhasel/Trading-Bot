#!/usr/bin/env python3
# trading_bot/ui/app.py
"""Lightweight Flask web UI for the trading bot."""

from __future__ import annotations
import sys, os, json, logging
from pathlib import Path
from decimal import Decimal

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv
from bot.client import BinanceClient, BinanceAPIError, NetworkError
from bot.orders import OrderManager
from bot.validators import validate_order_params
from bot.twap import TWAPExecutor
from bot.logging_config import setup_logging

load_dotenv()
logger = setup_logging(log_dir="logs", log_file="trading_bot.log")

app = Flask(__name__)

def get_client():
    key    = os.getenv("BINANCE_API_KEY", "")
    secret = os.getenv("BINANCE_API_SECRET", "")
    if not key or not secret:
        raise ValueError("BINANCE_API_KEY and BINANCE_API_SECRET must be set in .env")
    return BinanceClient(api_key=key, api_secret=secret)

# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/ping")
def ping():
    try:
        client = get_client()
        ok = client.ping()
        return jsonify({"ok": ok})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})

@app.route("/api/price/<symbol>")
def price(symbol):
    try:
        client = get_client()
        data = client.get_symbol_price(symbol.upper())
        return jsonify(data)
    except (BinanceAPIError, NetworkError) as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/account")
def account():
    try:
        client = get_client()
        data = client.get_account_info()
        return jsonify({
            "totalWalletBalance":    data.get("totalWalletBalance"),
            "totalMarginBalance":    data.get("totalMarginBalance"),
            "availableBalance":      data.get("availableBalance"),
            "totalUnrealizedProfit": data.get("totalUnrealizedProfit"),
            "assets": [
                a for a in data.get("assets", [])
                if float(a.get("walletBalance", 0)) > 0
            ]
        })
    except (BinanceAPIError, NetworkError, ValueError) as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/open-orders")
def open_orders():
    symbol = request.args.get("symbol")
    try:
        client = get_client()
        orders = client.get_open_orders(symbol=symbol or None)
        return jsonify({"orders": orders})
    except (BinanceAPIError, NetworkError, ValueError) as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/place-order", methods=["POST"])
def place_order():
    body = request.get_json(force=True) or {}
    try:
        params = validate_order_params(
            symbol     = body.get("symbol", ""),
            side       = body.get("side", ""),
            order_type = body.get("order_type", ""),
            quantity   = body.get("quantity", 0),
            price      = body.get("price") or None,
            stop_price = body.get("stop_price") or None,
        )
        client  = get_client()
        manager = OrderManager(client)
        result  = manager.dispatch(params)
        return jsonify({"success": True, "order": result})
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except BinanceAPIError as e:
        return jsonify({"success": False, "error": f"Binance [{e.code}]: {e.message}"}), 400
    except NetworkError as e:
        return jsonify({"success": False, "error": str(e)}), 503
    except Exception as e:
        logger.exception("Unexpected error: %s", e)
        return jsonify({"success": False, "error": str(e)}), 500

@app.route("/api/twap", methods=["POST"])
def twap():
    body = request.get_json(force=True) or {}
    try:
        client = get_client()
        executor = TWAPExecutor(
            client           = client,
            symbol           = body.get("symbol", ""),
            side             = body.get("side", ""),
            total_quantity   = Decimal(str(body.get("quantity", 0))),
            num_slices       = int(body.get("num_slices", 5)),
            interval_seconds = float(body.get("interval_seconds", 60)),
            price            = Decimal(str(body["price"])) if body.get("price") else None,
        )
        dry_run = bool(body.get("dry_run", True))
        results = executor.run(dry_run=dry_run)
        return jsonify({"success": True, "results": results, "plan": executor.summary()})
    except (ValueError, BinanceAPIError, NetworkError) as e:
        return jsonify({"success": False, "error": str(e)}), 400

@app.route("/api/logs")
def logs():
    try:
        log_path = Path("logs/trading_bot.log")
        if not log_path.exists():
            return jsonify({"lines": []})
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        return jsonify({"lines": lines[-100:]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True, port=5050)
