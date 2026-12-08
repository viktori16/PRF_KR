"""URM — Unlimited Register Machine (счётчиковая RAM-машина).

Команды (регистры нумеруются с единицы, команды с нуля):
    Z(n)       R[n] := 0
    S(n)       R[n] := R[n] + 1
    T(m, n)    R[n] := R[m]
    J(m, n, q) если R[m] = R[n], перейти к команде q, иначе к следующей

Вход записывается в R1..Rk, результат читается из R1. Машина останавливается,
когда номер следующей команды выходит за пределы программы.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


class URMError(Exception):
    """Базовая ошибка URM."""


class URMSyntaxError(URMError):
    """Ошибка в тексте программы."""


class URMStepLimit(URMError):
    """Превышен лимит шагов."""


_OPERANDS = {"Z": 1, "S": 1, "T": 2, "J": 3}
_LINE = re.compile(r"^(?:(\d+)\s*:)?\s*([ZSTJzstj])\s*\(([^)]*)\)$")


@dataclass(frozen=True)
class Instruction:
    op: str
    args: tuple[int, ...]

    def __str__(self) -> str:
        return f"{self.op}({', '.join(str(a) for a in self.args)})"


@dataclass
class TraceRow:
    pc: int
    instruction: Instruction
    registers: dict[int, int]


@dataclass
class RunResult:
    result: int
    steps: int
    registers: dict[int, int]
    trace: list[TraceRow] = field(default_factory=list)


def parse(text: str) -> list[Instruction]:
    """Разобрать текст программы. Допускаются пустые строки, # и номера 0:."""
    program: list[Instruction] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        match = _LINE.match(line)
        if not match:
            raise URMSyntaxError(f"строка {lineno}: не удалось разобрать «{line}»")
        number, op, operands = match.groups()
        if number is not None and int(number) != len(program):
            raise URMSyntaxError(
                f"строка {lineno}: номер {number}, ожидался {len(program)}")
        op = op.upper()
        try:
            args = tuple(int(a) for a in operands.split(","))
        except ValueError:
            raise URMSyntaxError(
                f"строка {lineno}: операнды должны быть целыми числами") from None
        if len(args) != _OPERANDS[op]:
            raise URMSyntaxError(
                f"строка {lineno}: команда {op} принимает {_OPERANDS[op]} операнда(ов)")
        registers = args[:2] if op == "J" else args
        if any(r < 1 for r in registers):
            raise URMSyntaxError(f"строка {lineno}: номера регистров начинаются с 1")
        if op == "J" and args[2] < 0:
            raise URMSyntaxError(f"строка {lineno}: номер команды не может быть < 0")
        program.append(Instruction(op, args))
    return program


def run(program: list[Instruction], inputs: tuple[int, ...] | list[int],
        max_steps: int = 1_000_000, trace: bool = False,
        trace_limit: int = 10_000) -> RunResult:
    """Выполнить программу. Результат — содержимое R1 после остановки."""
    regs: dict[int, int] = {}
    for index, value in enumerate(inputs, start=1):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise URMError(f"вход должен быть целым числом >= 0: {value!r}")
        regs[index] = value

    rows: list[TraceRow] = []
    pc = 0
    steps = 0
    while 0 <= pc < len(program):
        if steps >= max_steps:
            raise URMStepLimit(f"превышен лимит шагов: {max_steps}")
        ins = program[pc]
        if trace and len(rows) < trace_limit:
            rows.append(TraceRow(pc, ins, dict(regs)))
        steps += 1
        a = ins.args
        if ins.op == "Z":
            regs[a[0]] = 0
            pc += 1
        elif ins.op == "S":
            regs[a[0]] = regs.get(a[0], 0) + 1
            pc += 1
        elif ins.op == "T":
            regs[a[1]] = regs.get(a[0], 0)
            pc += 1
        else:
            pc = a[2] if regs.get(a[0], 0) == regs.get(a[1], 0) else pc + 1
    return RunResult(regs.get(1, 0), steps, dict(regs), rows)


def run_text(text: str, inputs: tuple[int, ...] | list[int], **kwargs) -> RunResult:
    """Разобрать и выполнить программу, заданную текстом."""
    return run(parse(text), inputs, **kwargs)
