"""Репозиторий: функции, метки, история вычислений, журнал, настройки."""
from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

from ..core.prf import Function, PRFError, from_dict
from .database import Database

logger = logging.getLogger("prf.db")


class DBError(Exception):
    """Базовая ошибка слоя БД."""


class NotFoundError(DBError):
    """Запись не найдена."""


class DuplicateNameError(DBError):
    """Активная функция с таким именем уже существует."""


class ValidationError(DBError):
    """Некорректные входные данные."""


@dataclass
class StoredFunction:
    id: int
    name: str
    description: str
    definition: dict[str, Any]
    tags: list[str]
    created_at: str
    deleted_at: str | None = None

    def build(self) -> Function:
        """Собрать вычислимую функцию из сохранённого описания."""
        return from_dict(self.definition)


@dataclass
class StoredRun:
    id: int
    function_id: int | None
    function_name: str
    model: str
    args: list[int]
    result: int
    steps: int
    seconds: float
    created_at: str


@dataclass
class LogEntry:
    id: int
    created_at: str
    level: str
    logger: str
    message: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean_name(name: str) -> str:
    name = (name or "").strip()
    if not name or len(name) > 100:
        raise ValidationError("имя функции: от 1 до 100 символов")
    return name


def _clean_tag(tag: str) -> str:
    tag = (tag or "").strip().lower()
    if not tag or len(tag) > 40:
        raise ValidationError("метка: от 1 до 40 символов")
    return tag


class Repository:
    def __init__(self, db: Database) -> None:
        self.db = db

    def _to_function(self, row: sqlite3.Row) -> StoredFunction:
        tag_rows = self.db.query(
            "SELECT t.name FROM tags t JOIN function_tags ft ON ft.tag_id = t.id "
            "WHERE ft.function_id = ? ORDER BY t.name", (row["id"],))
        return StoredFunction(
            id=row["id"], name=row["name"], description=row["description"],
            definition=json.loads(row["definition"]),
            tags=[r["name"] for r in tag_rows],
            created_at=row["created_at"], deleted_at=row["deleted_at"])

    @staticmethod
    def _definition(function: Function | dict[str, Any]) -> dict[str, Any]:
        data = function.to_dict() if isinstance(function, Function) else dict(function)
        try:
            from_dict(data)
        except (PRFError, KeyError, TypeError) as exc:
            raise ValidationError(f"некорректное описание функции: {exc}") from exc
        return data

    @staticmethod
    def _write_tags(conn: sqlite3.Connection, function_id: int,
                    tags: Iterable[str]) -> None:
        conn.execute("DELETE FROM function_tags WHERE function_id = ?", (function_id,))
        for tag in sorted({_clean_tag(t) for t in tags}):
            conn.execute("INSERT OR IGNORE INTO tags(name) VALUES (?)", (tag,))
            tag_id = conn.execute(
                "SELECT id FROM tags WHERE name = ?", (tag,)).fetchone()[0]
            conn.execute(
                "INSERT OR IGNORE INTO function_tags(function_id, tag_id) VALUES (?, ?)",
                (function_id, tag_id))

    def add_function(self, name: str, function: Function | dict[str, Any],
                     description: str = "", tags: Iterable[str] = ()) -> StoredFunction:
        name = _clean_name(name)
        definition = self._definition(function)
        try:
            with self.db.transaction() as conn:
                cursor = conn.execute(
                    "INSERT INTO functions(name, description, definition, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    (name, description.strip(),
                     json.dumps(definition, ensure_ascii=False), _now()))
                function_id = cursor.lastrowid
                self._write_tags(conn, function_id, tags)
        except sqlite3.IntegrityError:
            raise DuplicateNameError(f"функция «{name}» уже существует") from None
        logger.info("Добавлена функция «%s»", name)
        return self.get_function(function_id)

    def get_function(self, function_id: int,
                     include_deleted: bool = False) -> StoredFunction:
        sql = "SELECT * FROM functions WHERE id = ?"
        if not include_deleted:
            sql += " AND deleted_at IS NULL"
        rows = self.db.query(sql, (function_id,))
        if not rows:
            raise NotFoundError(f"функция с id={function_id} не найдена")
        return self._to_function(rows[0])

    def get_by_name(self, name: str) -> StoredFunction:
        rows = self.db.query(
            "SELECT * FROM functions WHERE name = ? AND deleted_at IS NULL",
            (name.strip(),))
        if not rows:
            raise NotFoundError(f"функция «{name}» не найдена")
        return self._to_function(rows[0])

    def list_functions(self, tag: str | None = None,
                       search: str | None = None) -> list[StoredFunction]:
        """Активные функции по алфавиту; поиск по имени и описанию без учёта регистра.

        Сортировка и поиск выполняются в Python: SQLite считает регистронезависимыми
        только латинские буквы, а имена здесь могут быть на русском.
        """
        sql = "SELECT f.* FROM functions f"
        where = ["f.deleted_at IS NULL"]
        params: list[Any] = []
        if tag:
            sql += (" JOIN function_tags ft ON ft.function_id = f.id"
                    " JOIN tags t ON t.id = ft.tag_id")
            where.append("t.name = ?")
            params.append(_clean_tag(tag))
        sql += " WHERE " + " AND ".join(where)
        found = [self._to_function(r) for r in self.db.query(sql, tuple(params))]
        if search and search.strip():
            needle = search.strip().casefold()
            found = [f for f in found
                     if needle in f.name.casefold()
                     or needle in f.description.casefold()]
        return sorted(found, key=lambda f: f.name.casefold())

    def count_functions(self, include_deleted: bool = False) -> int:
        sql = "SELECT COUNT(*) FROM functions"
        if not include_deleted:
            sql += " WHERE deleted_at IS NULL"
        return self.db.query(sql)[0][0]

    def update_function(self, function_id: int, *, name: str | None = None,
                        description: str | None = None,
                        function: Function | dict[str, Any] | None = None,
                        tags: Iterable[str] | None = None) -> StoredFunction:
        current = self.get_function(function_id)
        new_name = _clean_name(name) if name is not None else current.name
        new_desc = description.strip() if description is not None else current.description
        new_def = (self._definition(function) if function is not None
                   else current.definition)
        try:
            with self.db.transaction() as conn:
                conn.execute(
                    "UPDATE functions SET name = ?, description = ?, definition = ? "
                    "WHERE id = ?",
                    (new_name, new_desc, json.dumps(new_def, ensure_ascii=False),
                     function_id))
                if tags is not None:
                    self._write_tags(conn, function_id, tags)
        except sqlite3.IntegrityError:
            raise DuplicateNameError(f"функция «{new_name}» уже существует") from None
        logger.info("Изменена функция «%s»", new_name)
        return self.get_function(function_id)

    def list_tags(self) -> list[tuple[str, int]]:
        """Метки и число активных функций с ними."""
        rows = self.db.query(
            "SELECT t.name AS name, COUNT(*) AS n FROM tags t "
            "JOIN function_tags ft ON ft.tag_id = t.id "
            "JOIN functions f ON f.id = ft.function_id AND f.deleted_at IS NULL "
            "GROUP BY t.id ORDER BY t.name")
        return [(r["name"], r["n"]) for r in rows]

    def delete_function(self, function_id: int) -> StoredFunction:
        """Мягкое удаление: запись остаётся в БД и может быть восстановлена."""
        stored = self.get_function(function_id)
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE functions SET deleted_at = ?, deleted_seq = "
                "(SELECT COALESCE(MAX(deleted_seq), 0) + 1 FROM functions) "
                "WHERE id = ? AND deleted_at IS NULL", (_now(), function_id))
        logger.info("Удалена функция «%s»", stored.name)
        return stored

    def list_deleted(self) -> list[StoredFunction]:
        rows = self.db.query(
            "SELECT * FROM functions WHERE deleted_at IS NOT NULL "
            "ORDER BY deleted_seq DESC")
        return [self._to_function(r) for r in rows]

    def restore_function(self, function_id: int) -> StoredFunction:
        stored = self.get_function(function_id, include_deleted=True)
        if stored.deleted_at is None:
            raise NotFoundError(f"функция «{stored.name}» не удалена")
        try:
            with self.db.transaction() as conn:
                conn.execute(
                    "UPDATE functions SET deleted_at = NULL, deleted_seq = NULL "
                    "WHERE id = ?", (function_id,))
        except sqlite3.IntegrityError:
            raise DuplicateNameError(
                f"нельзя восстановить: имя «{stored.name}» уже занято") from None
        logger.info("Восстановлена функция «%s»", stored.name)
        return self.get_function(function_id)

    def restore_last_deleted(self) -> StoredFunction | None:
        """Вернуть функцию, удалённую последней. None, если удалённых нет."""
        deleted = self.list_deleted()
        if not deleted:
            return None
        return self.restore_function(deleted[0].id)

    def purge_deleted(self) -> int:
        """Окончательно удалить все мягко удалённые функции и неиспользуемые метки."""
        with self.db.transaction() as conn:
            count = conn.execute(
                "DELETE FROM functions WHERE deleted_at IS NOT NULL").rowcount
            conn.execute(
                "DELETE FROM tags WHERE id NOT IN (SELECT tag_id FROM function_tags)")
        logger.info("Окончательно удалено функций: %d", count)
        return count

    def record_run(self, model: str, args: Iterable[int], result: int, steps: int,
                   seconds: float, function_id: int | None = None,
                   function_name: str | None = None) -> StoredRun:
        if function_id is not None and function_name is None:
            function_name = self.get_function(function_id, include_deleted=True).name
        with self.db.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO runs(function_id, function_name, model, args, result, "
                "steps, seconds, execution_time, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (function_id, function_name or "", model, json.dumps(list(args)),
                 result, steps, seconds, seconds, _now()))
            run_id = cursor.lastrowid
        return self._get_run(run_id)

    @staticmethod
    def _to_run(row: sqlite3.Row) -> StoredRun:
        return StoredRun(
            id=row["id"], function_id=row["function_id"],
            function_name=row["function_name"], model=row["model"],
            args=json.loads(row["args"]), result=row["result"], steps=row["steps"],
            seconds=row["execution_time"], created_at=row["created_at"])

    def _get_run(self, run_id: int) -> StoredRun:
        rows = self.db.query("SELECT * FROM runs WHERE id = ?", (run_id,))
        if not rows:
            raise NotFoundError(f"запись истории {run_id} не найдена")
        return self._to_run(rows[0])

    def list_runs(self, limit: int = 100, function_id: int | None = None,
                  model: str | None = None) -> list[StoredRun]:
        where, params = [], []
        if function_id is not None:
            where.append("function_id = ?")
            params.append(function_id)
        if model:
            where.append("model = ?")
            params.append(model)
        sql = "SELECT * FROM runs"
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        return [self._to_run(r) for r in self.db.query(sql, tuple(params))]

    def delete_run(self, run_id: int) -> bool:
        """Удалить одну запись истории вычислений."""
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM runs WHERE id = ?", (run_id,))
            deleted = cursor.rowcount > 0
        if not deleted:
            raise NotFoundError(f"запись истории {run_id} не найдена")
        logger.info("Удалена запись истории вычислений %d", run_id)
        return True

    def clear_runs(self) -> int:
        with self.db.transaction() as conn:
            count = conn.execute("DELETE FROM runs").rowcount
        logger.info("История вычислений очищена (%d записей)", count)
        return count

    def add_log(self, level: str, logger_name: str, message: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO logs(created_at, level, logger, message) VALUES (?, ?, ?, ?)",
                (_now(), level, logger_name, message))

    def list_logs(self, limit: int = 200, level: str | None = None) -> list[LogEntry]:
        sql, params = "SELECT * FROM logs", []
        if level:
            sql += " WHERE level = ?"
            params.append(level.upper())
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        return [LogEntry(r["id"], r["created_at"], r["level"], r["logger"], r["message"])
                for r in self.db.query(sql, tuple(params))]

    def clear_logs(self) -> int:
        with self.db.transaction() as conn:
            return conn.execute("DELETE FROM logs").rowcount

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        rows = self.db.query("SELECT value FROM settings WHERE key = ?", (key,))
        return rows[0]["value"] if rows else default

    def set_setting(self, key: str, value: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value))
