"""Прикладной слой: вся логика окна, не зависящая от Qt."""
from __future__ import annotations

import functools
import html
import re
import time
from dataclasses import dataclass, field

from ..core import compare as compare_module
from ..core import post, turing, urm
from ..core.compiler import compile_prf
from ..core.machine_programs import POST_PROGRAMS, TURING_PROGRAMS
from ..core.post import PostError
from ..core.prf import Compose, Function, Mu, PrimRec, PRFError
from ..core.turing import TuringError
from ..core.urm import URMError
from ..db.repository import (DBError, LogEntry, Repository, StoredFunction,
                             StoredRun)

KINDS = ("compose", "primrec", "mu")
THEMES = ("light", "dark")


class UserError(Exception):
    """Ошибка, текст которой можно показать пользователю."""


_KNOWN = (PRFError, URMError, TuringError, PostError, DBError, ValueError)


def _friendly(method):
    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except UserError:
            raise
        except _KNOWN as exc:
            raise UserError(str(exc)) from exc
    return wrapper


@dataclass(frozen=True)
class Frame:
    """Один кадр пошагового воспроизведения."""
    label: str
    tape: str = ""
    head_index: int = -1


@dataclass
class RunOutcome:
    function: str
    model: str
    args: tuple[int, ...]
    result: int
    steps: int
    seconds: float
    frames: list[Frame] = field(default_factory=list)


def format_args(args) -> str:
    return " ".join(str(a) for a in args)


def format_seconds(seconds: float) -> str:
    return f"{seconds * 1000:.2f} мс"


def parse_names(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


def frame_to_html(frame: Frame) -> str:
    """Лента с подсвеченной ячейкой головки в виде HTML для QLabel."""
    if not frame.tape:
        return html.escape(frame.label)
    if frame.head_index < 0:
        return html.escape(frame.tape)
    cells = []
    for index, symbol in enumerate(frame.tape):
        cell = html.escape(symbol)
        if index == frame.head_index:
            cells.append(
                f'<span style="background-color:#f5a623; color:#000000;">'
                f'&nbsp;{cell}&nbsp;</span>')
        else:
            cells.append(f"&nbsp;{cell}&nbsp;")
    return "".join(cells)


def _strip_name(definition: dict) -> dict:
    return {key: value for key, value in definition.items() if key != "name"}


class AppService:
    def __init__(self, repository: Repository, max_steps: int = 2_000_000,
                 trace_limit: int = 5_000) -> None:
        self.repo = repository
        self.max_steps = max_steps
        self.trace_limit = trace_limit

    def functions(self, tag: str | None = None,
                  search: str | None = None) -> list[StoredFunction]:
        return self.repo.list_functions(tag=tag, search=search)

    def tags(self) -> list[tuple[str, int]]:
        return self.repo.list_tags()

    @_friendly
    def get_function(self, function_id: int) -> StoredFunction:
        return self.repo.get_function(function_id)

    @_friendly
    def get_by_name(self, name: str) -> StoredFunction:
        return self.repo.get_by_name(name)

    def machine_key(self, stored: StoredFunction) -> str | None:
        """Имя готовой программы машин Тьюринга и Поста для этой функции."""
        definition = _strip_name(stored.definition)
        for key, function in compare_module.MACHINE_FUNCTIONS.items():
            if _strip_name(function.to_dict()) == definition:
                return key
        return None

    def models_for(self, stored: StoredFunction) -> list[str]:
        models = ["ПРФ", "URM"]
        if self.machine_key(stored):
            models += ["Тьюринг", "Пост"]
        return models

    @staticmethod
    def parse_args(text: str, arity: int) -> tuple[int, ...]:
        parts = [p for p in re.split(r"[\s,;]+", text.strip()) if p]
        try:
            values = tuple(int(p) for p in parts)
        except ValueError:
            raise UserError("аргументы должны быть целыми числами") from None
        if any(v < 0 for v in values):
            raise UserError("аргументы не могут быть отрицательными")
        if len(values) != arity:
            raise UserError(f"нужно аргументов: {arity}, введено: {len(values)}")
        return values

    @_friendly
    def run(self, stored: StoredFunction, model: str,
            args: tuple[int, ...]) -> RunOutcome:
        if model not in self.models_for(stored):
            raise UserError(
                f"для функции «{stored.name}» нет программы модели «{model}»")
        function = stored.build()
        key = self.machine_key(stored)
        if model == "ПРФ":
            start = time.perf_counter()
            result, ctx = function.evaluate(
                *args, max_steps=self.max_steps, trace=True)
            seconds = time.perf_counter() - start
            steps = ctx.steps
            frames = [Frame(line) for line in ctx.trace]
        elif model == "URM":
            program = compile_prf(function)
            start = time.perf_counter()
            outcome = urm.run(program, args, max_steps=self.max_steps, trace=True,
                              trace_limit=self.trace_limit)
            seconds = time.perf_counter() - start
            result, steps = outcome.result, outcome.steps
            frames = [Frame(f"{row.pc}: {row.instruction}", _registers(row.registers))
                      for row in outcome.trace]
            frames.append(Frame("конец", _registers(outcome.registers)))
        elif model == "Тьюринг":
            program = turing.parse(TURING_PROGRAMS[key])
            start = time.perf_counter()
            outcome = turing.run(program, args, max_steps=self.max_steps, trace=True,
                                 trace_limit=self.trace_limit)
            seconds = time.perf_counter() - start
            result, steps = outcome.result, outcome.steps
            frames = [Frame(f"шаг {row.step}: состояние {row.state}", row.tape,
                            row.head_index) for row in outcome.trace]
        else:
            program = post.parse(POST_PROGRAMS[key])
            start = time.perf_counter()
            outcome = post.run(program, args, max_steps=self.max_steps, trace=True,
                               trace_limit=self.trace_limit)
            seconds = time.perf_counter() - start
            result, steps = outcome.result, outcome.steps
            frames = [Frame(f"шаг {row.step}: команда {row.command}", row.tape,
                            row.head_index) for row in outcome.trace]
            frames.append(Frame("остановка", outcome.tape, outcome.head_index))
        self.repo.record_run(model, args, result, steps, seconds,
                             function_id=stored.id, function_name=stored.name)
        return RunOutcome(stored.name, model, tuple(args), result, steps, seconds,
                          frames)

    @_friendly
    def compare(self, stored: StoredFunction, args: tuple[int, ...]):
        """Вычислить во всех доступных моделях и записать каждый запуск в историю."""
        key = self.machine_key(stored)
        if key:
            runs = compare_module.compare_all(key, args, self.max_steps)
        else:
            runs = compare_module.compare(stored.build(), args, self.max_steps)
        for run in runs:
            self.repo.record_run(run.model, args, run.result, run.steps, run.seconds,
                                 function_id=stored.id, function_name=stored.name)
        return runs

    @_friendly
    def construct(self, kind: str, first: str, second: str = "",
                  inner: list[str] | tuple[str, ...] = ()) -> Function:
        """Собрать функцию из сохранённых по имени: суперпозиция, рекурсия, минимизация."""
        def resolve(name: str) -> Function:
            if not name:
                raise UserError("выберите функцию")
            return self.repo.get_by_name(name).build()

        if kind == "compose":
            if not inner:
                raise UserError("укажите внутренние функции через запятую")
            return Compose(resolve(first), [resolve(name) for name in inner])
        if kind == "primrec":
            return PrimRec(resolve(first), resolve(second))
        if kind == "mu":
            return Mu(resolve(first))
        raise UserError(f"неизвестный оператор: {kind}")

    @_friendly
    def create_function(self, name: str, description: str, tags_text: str, kind: str,
                        first: str, second: str = "",
                        inner: list[str] | tuple[str, ...] = ()) -> StoredFunction:
        function = self.construct(kind, first, second, inner)
        tags = parse_names(tags_text) + ["пользовательская"]
        return self.repo.add_function(name, function, description, tags=tags)

    @_friendly
    def delete_function(self, function_id: int) -> StoredFunction:
        return self.repo.delete_function(function_id)

    @_friendly
    def restore_last(self) -> StoredFunction | None:
        return self.repo.restore_last_deleted()

    @_friendly
    def purge_deleted(self) -> int:
        return self.repo.purge_deleted()

    def deleted_count(self) -> int:
        return len(self.repo.list_deleted())

    def history(self, limit: int = 200) -> list[StoredRun]:
        return self.repo.list_runs(limit=limit)

    def clear_history(self) -> int:
        return self.repo.clear_runs()

    def logs(self, level: str | None = None, limit: int = 300) -> list[LogEntry]:
        return self.repo.list_logs(limit=limit, level=level)

    def clear_logs(self) -> int:
        return self.repo.clear_logs()

    def get_theme(self) -> str:
        theme = self.repo.get_setting("theme", "light")
        return theme if theme in THEMES else "light"

    def set_theme(self, theme: str) -> None:
        if theme not in THEMES:
            raise UserError(f"неизвестная тема: {theme}")
        self.repo.set_setting("theme", theme)


def _registers(registers: dict[int, int]) -> str:
    if not registers:
        return "регистры пусты"
    return "  ".join(f"R{index}={value}" for index, value in sorted(registers.items()))
