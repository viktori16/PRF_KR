"""Настройка логирования приложения."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def setup_logging(log_dir: str | Path = "logs", level: int = logging.INFO,
                  console_level: int | None = None) -> logging.Logger:
    """Создать логгер «prf» с выводом в файл и консоль (повторный вызов безопасен).

    console_level задаёт уровень только для консоли (по умолчанию равен level).
    """
    logger = logging.getLogger("prf")
    if logger.handlers:
        return logger
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(LOG_FORMAT)
    file_handler = RotatingFileHandler(
        Path(log_dir) / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(formatter)
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.setLevel(level if console_level is None else console_level)
    logger.setLevel(level)
    logger.addHandler(file_handler)
    logger.addHandler(console)
    return logger
