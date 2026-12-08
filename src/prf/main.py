"""Точка входа: запуск графического приложения."""
from __future__ import annotations

import logging
import os
import sys

from .app.service import AppService
from .db import Database, Repository, default_db_path
from .db.log_handler import attach_db_logging
from .db.seed import seed_if_empty
from .logger import setup_logging

logger = logging.getLogger("prf.main")


def main(argv: list[str] | None = None) -> int:
    from PySide6.QtWidgets import QApplication

    from .ui.main_window import MainController

    setup_logging(os.environ.get("PRF_LOG_DIR", "logs"))
    repository = Repository(Database(default_db_path()))
    attach_db_logging(repository)
    seed_if_empty(repository)

    app = QApplication(argv if argv is not None else sys.argv)
    controller = MainController(AppService(repository))
    controller.show()
    logger.info("Приложение запущено, функций в библиотеке: %d",
                repository.count_functions())
    code = app.exec()
    logger.info("Приложение закрыто")
    return code
