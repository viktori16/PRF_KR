"""Подключение к SQLite и схема базы данных."""
from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS functions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    definition TEXT NOT NULL,
    created_at TEXT NOT NULL,
    deleted_at TEXT,
    deleted_seq INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_functions_name_active
    ON functions(name) WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS function_tags (
    function_id INTEGER NOT NULL REFERENCES functions(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (function_id, tag_id)
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    function_id INTEGER REFERENCES functions(id) ON DELETE SET NULL,
    function_name TEXT NOT NULL,
    model TEXT NOT NULL,
    args TEXT NOT NULL,
    result INTEGER NOT NULL,
    steps INTEGER NOT NULL,
    seconds REAL NOT NULL,
    execution_time REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    level TEXT NOT NULL,
    logger TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def default_db_path() -> str:
    """Единый путь к БД независимо от текущей рабочей директории.

    При отсутствии PRF_DB_PATH база хранится в <корень проекта>/data/prf.db.
    Это тот же файл, который контейнеры используют через bind mount ./data:/data.
    """
    configured = os.environ.get("PRF_DB_PATH")
    if configured:
        return configured
    project_root = Path(__file__).resolve().parents[3]
    return str(project_root / "data" / "prf.db")


class Database:
    """Обёртка над соединением sqlite3 с блокировкой и транзакциями."""

    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(
            self.path, check_same_thread=False, timeout=30.0
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA busy_timeout = 30000")
        if self.path != ":memory:":
            # Несколько процессов (настольное и веб-приложение) безопасно
            # читают и записывают один SQLite-файл.
            self._conn.execute("PRAGMA journal_mode = WAL")
        self.lock = threading.RLock()
        self._migrate()

    def _migrate(self) -> None:
        with self.lock:
            version = self._conn.execute("PRAGMA user_version").fetchone()[0]
            if version < 1:
                self._conn.executescript(SCHEMA)
            if version < 2:
                columns = {row[1] for row in self._conn.execute("PRAGMA table_info(runs)")}
                if "execution_time" not in columns:
                    self._conn.execute(
                        "ALTER TABLE runs ADD COLUMN execution_time REAL NOT NULL DEFAULT 0")
                self._conn.execute(
                    "UPDATE runs SET execution_time = seconds WHERE execution_time = 0")
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self._conn.commit()

    @property
    def version(self) -> int:
        with self.lock:
            return self._conn.execute("PRAGMA user_version").fetchone()[0]

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Блок изменений: фиксируется при успехе, откатывается при ошибке."""
        with self.lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self) -> None:
        with self.lock:
            self._conn.close()
