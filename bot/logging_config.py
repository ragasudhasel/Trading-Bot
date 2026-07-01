# trading_bot/bot/logging_config.py
"""
Centralized logging configuration.
Sets up dual-output logging: structured file logs + coloured console output.
"""

import logging
import logging.handlers
import os
import sys
from pathlib import Path

# ── Colour codes for terminal ────────────────────────────────────────────────
RESET   = "\033[0m"
BOLD    = "\033[1m"
RED     = "\033[31m"
YELLOW  = "\033[33m"
GREEN   = "\033[32m"
CYAN    = "\033[36m"
MAGENTA = "\033[35m"

LEVEL_COLOURS = {
    "DEBUG":    CYAN,
    "INFO":     GREEN,
    "WARNING":  YELLOW,
    "ERROR":    RED,
    "CRITICAL": MAGENTA,
}


class ColouredFormatter(logging.Formatter):
    """Formatter that adds ANSI colours to level names for console output."""

    def format(self, record: logging.LogRecord) -> str:
        colour = LEVEL_COLOURS.get(record.levelname, RESET)
        record.levelname = f"{colour}{BOLD}{record.levelname:<8}{RESET}"
        return super().format(record)


def setup_logging(
    log_dir: str = "logs",
    log_file: str = "trading_bot.log",
    console_level: int = logging.INFO,
    file_level: int = logging.DEBUG,
) -> logging.Logger:
    """
    Configure and return the root logger for the trading bot.

    Parameters
    ----------
    log_dir       : Directory where the log file will be stored.
    log_file      : Name of the rotating log file.
    console_level : Minimum level to show on the terminal.
    file_level    : Minimum level written to the log file.

    Returns
    -------
    logging.Logger : Configured root logger instance.
    """
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)
    full_log_path = log_path / log_file

    logger = logging.getLogger("trading_bot")
    logger.setLevel(logging.DEBUG)          # capture everything; handlers filter

    if logger.handlers:                     # avoid duplicate handlers on re-init
        logger.handlers.clear()

    # ── File handler (rotating, max 5 MB × 3 backups) ────────────────────────
    file_fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    fh = logging.handlers.RotatingFileHandler(
        full_log_path, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    fh.setLevel(file_level)
    fh.setFormatter(file_fmt)

    # ── Console handler ───────────────────────────────────────────────────────
    console_fmt = ColouredFormatter(
        fmt="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%H:%M:%S",
    )
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(console_level)
    ch.setFormatter(console_fmt)

    logger.addHandler(fh)
    logger.addHandler(ch)

    logger.info("Logging initialised -> file: %s", full_log_path.resolve())
    return logger
