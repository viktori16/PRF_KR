"""Запись событий логирования в таблицу logs."""
from __future__ import annotations

import logging

from .repository import Repository


class SQLiteLogHandler(logging.Handler):
    def __init__(self, repository: Repository, level: int = logging.INFO) -> None:
        super().__init__(level)
        self.repository = repository

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.repository.add_log(record.levelname, record.name, record.getMessage())
        except Exception:
            self.handleError(record)


def attach_db_logging(repository: Repository,
                      level: int = logging.INFO) -> SQLiteLogHandler:
    """Подключить запись в БД к логгеру «prf» и вернуть обработчик."""
    handler = SQLiteLogHandler(repository, level)
    root = logging.getLogger("prf")
    if root.level == logging.NOTSET or root.level > level:
        root.setLevel(level)
    root.addHandler(handler)
    return handler
