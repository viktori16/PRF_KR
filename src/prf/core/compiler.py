"""Компилятор ПРФ → URM.

Для каждого узла дерева функции генерируется фрагмент URM-программы:
    _gen(f, args, out, free)
вычисляет f от значений в регистрах args, пишет результат в регистр out
и использует как рабочие только регистры с номерами >= free.

Правило, на котором держится корректность: узел записывает в out только
после того, как закончил читать свои аргументы, поэтому out может совпадать
с одним из args.

Суперпозиция   — внутренние функции считаются во временные регистры,
                 затем их значения подаются внешней функции.
Рекурсия       — цикл со счётчиком: acc := g(x); пока k != y: acc := h(x, k, acc).
Минимизация    — цикл с проверкой f(x, k) = 0 (неограниченный цикл).
"""
from __future__ import annotations

from .prf import Compose, Function, Mu, PrimRec, PRFError, Proj, Succ, Zero
from .urm import Instruction


class CompileError(PRFError):
    """Узел дерева не поддерживается компилятором."""


class _Builder:
    def __init__(self) -> None:
        self.code: list[tuple[str, list[int]]] = []

    def emit(self, op: str, *args: int) -> int:
        self.code.append((op, list(args)))
        return len(self.code) - 1

    def here(self) -> int:
        return len(self.code)

    def patch_jump(self, index: int, target: int) -> None:
        self.code[index][1][2] = target


def _gen(b: _Builder, f: Function, args: list[int], out: int, free: int) -> None:
    if isinstance(f, Zero):
        b.emit("Z", out)
    elif isinstance(f, Succ):
        if args[0] != out:
            b.emit("T", args[0], out)
        b.emit("S", out)
    elif isinstance(f, Proj):
        source = args[f.index - 1]
        if source != out:
            b.emit("T", source, out)
    elif isinstance(f, Compose):
        k = len(f.gs)
        temps = [free + j for j in range(k)]
        for g, temp in zip(f.gs, temps):
            _gen(b, g, args, temp, free + k)
        _gen(b, f.h, temps, out, free + k)
    elif isinstance(f, PrimRec):
        k = f.g.arity
        xs, y = args[:k], args[k]
        acc, counter, scratch = free, free + 1, free + 2
        _gen(b, f.g, xs, acc, scratch)
        b.emit("Z", counter)
        loop = b.here()
        exit_jump = b.emit("J", counter, y, -1)
        _gen(b, f.h, xs + [counter, acc], acc, scratch)
        b.emit("S", counter)
        b.emit("J", counter, counter, loop)
        b.patch_jump(exit_jump, b.here())
        b.emit("T", acc, out)
    elif isinstance(f, Mu):
        counter, tmp, zero, scratch = free, free + 1, free + 2, free + 3
        b.emit("Z", counter)
        b.emit("Z", zero)
        loop = b.here()
        _gen(b, f.f, args + [counter], tmp, scratch)
        exit_jump = b.emit("J", tmp, zero, -1)
        b.emit("S", counter)
        b.emit("J", counter, counter, loop)
        b.patch_jump(exit_jump, b.here())
        b.emit("T", counter, out)
    else:
        raise CompileError(f"неизвестный узел: {type(f).__name__}")


def compile_prf(f: Function) -> list[Instruction]:
    """Скомпилировать функцию в URM-программу (вход R1..Rn, результат R1)."""
    n = f.arity
    builder = _Builder()
    _gen(builder, f, list(range(1, n + 1)), 1, max(n, 1) + 1)
    return [Instruction(op, tuple(a)) for op, a in builder.code]


def to_text(program: list[Instruction]) -> str:
    """Текст программы с нумерацией команд (его понимает urm.parse)."""
    return "\n".join(f"{i}: {ins}" for i, ins in enumerate(program))


def registers_used(program: list[Instruction]) -> int:
    """Наибольший номер регистра, который использует программа."""
    numbers = [1]
    for ins in program:
        numbers.extend(ins.args[:2] if ins.op == "J" else ins.args)
    return max(numbers)
