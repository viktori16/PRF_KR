"""Машина Тьюринга.

Формат программы, одно правило в строке:
    состояние символ -> новый_символ движение новое_состояние
Движение: L (влево), R (вправо), N (на месте). Пустая ячейка обозначается «_».
Комментарии после «#». Начальное состояние q0, состояние остановки halt.
Для пары (состояние, символ) допускается не более одного правила.

Кодирование чисел: n записывается как n+1 единиц, аргументы разделены одной
пустой ячейкой, головка стоит на первой единице первого аргумента.
Результат: число единиц на ленте минус одна.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

BLANK = "_"
HALT = "halt"
START = "q0"

_RULE = re.compile(r"^(\S+)\s+(\S)\s*->\s*(\S)\s+([LRNlrn])\s+(\S+)$")
_SHIFT = {"L": -1, "R": 1, "N": 0}


class TuringError(Exception):
    """Базовая ошибка машины Тьюринга."""


class TuringSyntaxError(TuringError):
    """Ошибка в тексте программы."""


class TuringStepLimit(TuringError):
    """Превышен лимит шагов."""


@dataclass(frozen=True)
class Rule:
    state: str
    symbol: str
    write: str
    move: str
    next_state: str

    def __str__(self) -> str:
        return f"{self.state} {self.symbol} -> {self.write} {self.move} {self.next_state}"


@dataclass
class Program:
    rules: dict[tuple[str, str], Rule]
    start: str = START


@dataclass
class TraceRow:
    step: int
    state: str
    tape: str
    head_index: int


@dataclass
class RunResult:
    result: int
    steps: int
    tape: str
    head_index: int
    trace: list[TraceRow] = field(default_factory=list)


def parse(text: str, start: str = START) -> Program:
    """Разобрать текст программы и проверить её согласованность."""
    rules: dict[tuple[str, str], Rule] = {}
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        match = _RULE.match(line)
        if not match:
            raise TuringSyntaxError(f"строка {lineno}: не удалось разобрать «{line}»")
        state, symbol, write, move, next_state = match.groups()
        if state == HALT:
            raise TuringSyntaxError(f"строка {lineno}: у состояния {HALT} не бывает правил")
        key = (state, symbol)
        if key in rules:
            raise TuringSyntaxError(
                f"строка {lineno}: правило для ({state}, {symbol}) уже задано")
        rules[key] = Rule(state, symbol, write, move.upper(), next_state)
    if not rules:
        raise TuringSyntaxError("программа пуста")
    states = {state for state, _ in rules}
    if start not in states:
        raise TuringSyntaxError(f"нет правил для начального состояния {start}")
    for rule in rules.values():
        if rule.next_state != HALT and rule.next_state not in states:
            raise TuringSyntaxError(
                f"правило «{rule}»: неизвестное состояние {rule.next_state}")
    return Program(rules, start)


def encode(inputs: tuple[int, ...] | list[int]) -> dict[int, str]:
    """Записать аргументы на ленту: n -> n+1 единиц, между числами одна пустая."""
    tape: dict[int, str] = {}
    position = 0
    for value in inputs:
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise TuringError(f"вход должен быть целым числом >= 0: {value!r}")
        for offset in range(value + 1):
            tape[position + offset] = "1"
        position += value + 2
    return tape


def render(tape: dict[int, str], head: int) -> tuple[str, int]:
    """Строка с содержимым ленты и индекс головки внутри этой строки."""
    cells = list(tape) + [head]
    low, high = min(cells), max(cells)
    text = "".join(tape.get(i, BLANK) for i in range(low, high + 1))
    return text, head - low


def run(program: Program, inputs: tuple[int, ...] | list[int],
        max_steps: int = 1_000_000, trace: bool = False,
        trace_limit: int = 10_000) -> RunResult:
    """Выполнить программу до состояния halt."""
    tape = encode(inputs)
    head = 0
    state = program.start
    steps = 0
    rows: list[TraceRow] = []

    def snapshot() -> None:
        if trace and len(rows) < trace_limit:
            text, index = render(tape, head)
            rows.append(TraceRow(steps, state, text, index))

    while state != HALT:
        if steps >= max_steps:
            raise TuringStepLimit(f"превышен лимит шагов: {max_steps}")
        symbol = tape.get(head, BLANK)
        rule = program.rules.get((state, symbol))
        if rule is None:
            raise TuringError(f"нет правила для состояния {state} и символа «{symbol}»")
        snapshot()
        if rule.write == BLANK:
            tape.pop(head, None)
        else:
            tape[head] = rule.write
        head += _SHIFT[rule.move]
        state = rule.next_state
        steps += 1
    snapshot()
    ones = sum(1 for value in tape.values() if value == "1")
    text, index = render(tape, head)
    return RunResult(max(ones - 1, 0), steps, text, index, rows)


def run_text(text: str, inputs: tuple[int, ...] | list[int], **kwargs) -> RunResult:
    """Разобрать и выполнить программу, заданную текстом."""
    return run(parse(text), inputs, **kwargs)
