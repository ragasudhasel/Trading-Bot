# Binance Futures Testnet Trading Bot

A clean, production-quality Python trading bot for the Binance Futures Testnet (USDT-M).  
Supports **MARKET**, **LIMIT**, and **STOP_MARKET** orders with full CLI, structured logging, and robust error handling.

---

## Features

| Feature | Details |
|---|---|
| Order types | MARKET · LIMIT · STOP_MARKET (bonus) |
| Sides | BUY · SELL |
| CLI | Click-based with full help text, env-var fallback, coloured output |
| Logging | Rotating file log + coloured console, DEBUG-level API traces |
| Error handling | Validation errors, Binance API errors, network failures |
| Signing | HMAC-SHA256 with automatic timestamp injection |
| Retries | Auto-retry on 429/5xx with exponential backoff |

---

## Project Structure

```
trading_bot/
├── bot/
│   ├── __init__.py          # Package exports
│   ├── client.py            # Binance REST client (signing, retries, exceptions)
│   ├── orders.py            # Order placement & response formatting
│   ├── validators.py        # Input validation (types, ranges, cross-field)
│   └── logging_config.py    # Dual-output logging setup
├── cli.py                   # Click CLI entry point
├── .env.example             # Credentials template
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Setup

### 1. Get Testnet Credentials

1. Go to [https://testnet.binancefuture.com](https://testnet.binancefuture.com)
2. Click **"Get Started"** → register/login with GitHub
3. Generate API Key & Secret from the **API Keys** section

### 2. Clone / Download

```bash
git clone <your-repo-url>
cd trading_bot
```

### 3. Create a Virtual Environment

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Credentials

```bash
# Copy the example file
cp .env.example .env

# Edit .env and fill in your keys
BINANCE_API_KEY=your_testnet_api_key_here
BINANCE_API_SECRET=your_testnet_api_secret_here
```

> **Security**: `.env` is in `.gitignore`. Never commit real credentials.

---

## How to Run

All commands follow the pattern:

```bash
python cli.py [GLOBAL OPTIONS] COMMAND [OPTIONS]
```

Global options (can also be set via env vars):

| Option | Env Var | Default |
|---|---|---|
| `--api-key` | `BINANCE_API_KEY` | *(required)* |
| `--api-secret` | `BINANCE_API_SECRET` | *(required)* |
| `--base-url` | — | `https://testnet.binancefuture.com` |
| `--log-level` | — | `INFO` |

---

### Examples

#### ✅ Ping the Testnet

```bash
python cli.py ping
```

#### 📊 Current Mark Price

```bash
python cli.py price BTCUSDT
```

#### 💰 Account Info

```bash
python cli.py account-info
```

#### 📋 List Open Orders

```bash
python cli.py open-orders --symbol BTCUSDT
```

#### 📈 Place a MARKET BUY Order

```bash
python cli.py place-order \
  --symbol BTCUSDT \
  --side BUY \
  --type MARKET \
  --quantity 0.001
```

#### 📉 Place a LIMIT SELL Order

```bash
python cli.py place-order \
  --symbol ETHUSDT \
  --side SELL \
  --type LIMIT \
  --quantity 0.01 \
  --price 3200
```

#### 🛑 Place a STOP_MARKET BUY Order (Bonus)

```bash
python cli.py place-order \
  --symbol BTCUSDT \
  --side BUY \
  --type STOP_MARKET \
  --quantity 0.001 \
  --stop-price 95000
```

#### 🔍 Verbose Debug Logging

```bash
python cli.py --log-level DEBUG place-order \
  --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

---

## Sample Output

```
──────────────────────────────────────────────────────
  ORDER REQUEST SUMMARY
──────────────────────────────────────────────────────
  Symbol     : BTCUSDT
  Side       : BUY
  Type       : MARKET
  Quantity   : 0.001
──────────────────────────────────────────────────────

┌─────────────────────────────────────────────────────┐
│               ORDER RESPONSE DETAILS                │
└─────────────────────────────────────────────────────┘
  Order ID      : 3917237645
  Client Ord ID : x-testnetbot-abc12
  Symbol        : BTCUSDT
  Side          : BUY
  Type          : MARKET
  Status        : FILLED
  Orig Qty      : 0.001
  Executed Qty  : 0.001
  Avg Price     : 97423.50
  Time In Force : GTC
  Update Time   : 1720000000000
──────────────────────────────────────────────────────

✔  Order placed successfully! Order ID: 3917237645
```

---

## Logging

Logs are written to `logs/trading_bot.log` (rotating, max 5 MB × 3 backups).

| Level | Where |
|---|---|
| DEBUG | File only (full API request/response) |
| INFO | Console + File (order lifecycle events) |
| WARNING/ERROR | Console + File (validation/API/network errors) |

---

## Assumptions

1. **Testnet only** — The `base_url` defaults to `https://testnet.binancefuture.com`. Change it for mainnet.
2. **USDT-M Futures** — All orders are placed on `/fapi/v1/order`. Coin-M (`/dapi`) is not supported.
3. **Quantity precision** — Binance enforces LOT_SIZE rules per symbol. Use quantities that comply with the testnet's step size (e.g. 0.001 BTC). The bot passes the value as-is; the API returns an error if precision is violated.
4. **LIMIT orders use GTC** (Good Till Canceled) time-in-force by default.
5. **No position management** — The bot places orders only; it does not track open positions.

---

## Requirements

```
requests>=2.31.0
urllib3>=2.0.0
click>=8.1.0
python-dotenv>=1.0.0
```

Python 3.9+ recommended.

---

## License

MIT
