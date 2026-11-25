"""Logging for the game server: to the console, and to logs/server.log when FILE_LOGGING is on."""

import logging
from logging import handlers
from pathlib import Path

from cococap import constants

FORMAT = "%(asctime)s | %(name)s | %(levelname)s | %(message)s"


def setup() -> None:
    logging.basicConfig(level=logging.INFO, format=FORMAT)
    if constants.FILE_LOGGING:
        log_file = Path("logs", "server.log")
        log_file.parent.mkdir(exist_ok=True)
        handler = handlers.RotatingFileHandler(log_file, maxBytes=5_242_880, backupCount=7, encoding="utf8")
        handler.setFormatter(logging.Formatter(FORMAT))
        logging.getLogger().addHandler(handler)
