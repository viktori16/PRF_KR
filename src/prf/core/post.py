"""Машина Поста.

Команды (номера с единицы, у каждой есть переход на следующую команду j):
    N: V j        поставить метку в текущую ячейку
    N: X j        стереть метку
    N: L j        сдвинуться влево
    N: R j        сдвинуться вправо
    N: ? a, b     если ячейка пуста — перейти к a, если отмечена — к b
    N: !          остановка
Комментарии после «#».

Кодирование чисел: n записывается как n+1 меток подряд, аргументы разделены
одной пустой ячейкой, головка стоит на первой метке первого аргумента.
Результат: число меток на ленте минус одна.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


class PostError(Exception):
    """Базовая ошибка машины Поста."""


class PostSyntaxError(PostError):
    """Ошибка в тексте программы."""


class PostStepLimit(PostError):
    """Превышен лимит шагов."""


_LINE = re.compile(r"^(?:(\d+)\s*[:.]\s*)?([VXLRvxlr?!])\s*(.*)$")


@dataclass(frozen=True)
class Command:
    op: str
    targets: tuple[int, ...]

    def __str__(self) -> str:
        if self.op == "!":
            return "!"
        if self.op == "?":
            return f"? {self.targets[0]}, {self.targets[1]}"
        return f"{self.op} {self.targets[0]}"


@dataclass
class TraceRow:
    step: int
    command: int
    tape: str
    head_index: int


@dataclass
class RunResult:
    result: int
    steps: int
    tape: str
    head_index: int
    trace: list[TraceRow] = field(default_factory=list)


def parse(text: str) -> list[Command]:
    """Разобрать текст программы и проверить номера переходов."""
    program: list[Command] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        match = _LINE.match(line)
        if not match:
            raise PostSyntaxError(f"строка {lineno}: не удалось разобрать «{line}»")
        number, op, rest = match.groups()
        op = op.upper()
        if number is not None and int(number) != len(program) + 1:
            raise PostSyntaxError(
                f"строка {lineno}: номер {number}, ожидался {len(program) + 1}")
        parts = [p for p in re.split(r"[,\s]+", rest.strip()) if p]
        expected = {"!": 0, "?": 2}.get(op, 1)
        try:
            targets = tuple(int(p) for p in parts)
        except ValueError:
            raise PostSyntaxError(
                f"строка {lineno}: номера переходов должны быть целыми") from None
        if len(targets) != expected:
            raise PostSyntaxError(
                f"строка {lineno}: команда {op} принимает переходов: {expected}")
        program.append(Command(op, targets))
    if not program:
        raise PostSyntaxError("программа пуста")
    for index, command in enumerate(program, start=1):
        for target in command.targets:
            if not 1 <= target <= len(program):
                raise PostSyntaxError(
                    f"команда {index}: переход на несуществующую команду {target}")
    return program


def encode(inputs: tuple[int, ...] | list[int]) -> set[int]:
    """Записать аргументы на ленту: n -> n+1 меток, между числами одна пустая."""
    marks: set[int] = set()
    position = 0
    for value in inputs:
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise PostError(f"вход должен быть целым числом >= 0: {value!r}")
        marks.update(range(position, position + value + 1))
        position += value + 2
    return marks


def render(marks: set[int], head: int) -> tuple[str, int]:
    """Строка с содержимым ленты («1» — метка, «_» — пусто) и индекс головки."""
    cells = list(marks) + [head]
    low, high = min(cells), max(cells)
    text = "".join("1" if i in marks else "_" for i in range(low, high + 1))
    return text, head - low


def run(program: list[Command], inputs: tuple[int, ...] | list[int],
        max_steps: int = 1_000_000, trace: bool = False,
        trace_limit: int = 10_000) -> RunResult:
    """Выполнить программу до команды остановки."""
    marks = encode(inputs)
    head = 0
    current = 1
    steps = 0
    rows: list[TraceRow] = []
    while True:
        if steps >= max_steps:
            raise PostStepLimit(f"превышен лимит шагов: {max_steps}")
        command = program[current - 1]
        if trace and len(rows) < trace_limit:
            text, index = render(marks, head)
            rows.append(TraceRow(steps, current, text, index))
        steps += 1
        op = command.op
        if op == "!":
            break
        if op == "V":
            marks.add(head)
        elif op == "X":
            marks.discard(head)
        elif op == "L":
            head -= 1
        elif op == "R":
            head += 1
        if op == "?":
            current = command.targets[1] if head in marks else command.targets[0]
        else:
            current = command.targets[0]
    text, index = render(marks, head)
    return RunResult(max(len(marks) - 1, 0), steps, text, index, rows)


def run_text(text: str, inputs: tuple[int, ...] | list[int], **kwargs) -> RunResult:
    """Разобрать и выполнить программу, заданную текстом."""
    return run(parse(text), inputs, **kwargs)
