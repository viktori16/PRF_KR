"""Ядро: примитивно рекурсивные функции (ПРФ).

Базовые функции: Zero (O), Succ (S), Proj (I_n^i).
Операторы: Compose (суперпозиция), PrimRec (примитивная рекурсия),
а также Mu (минимизация), которая выводит за пределы класса ПРФ.
"""
from __future__ import annotations

from typing import Any, Sequence


class PRFError(Exception):
    """Базовая ошибка ядра ПРФ."""


class ArityError(PRFError):
    """Несогласованность арности функций."""


class StepLimitExceeded(PRFError):
    """Превышен лимит шагов вычисления."""


class EvalContext:
    """Контекст вычисления: счётчик шагов и трассировка."""

    def __init__(self, max_steps: int = 5_000_000, trace: bool = False,
                 trace_limit: int = 10_000) -> None:
        self.steps = 0
        self.max_steps = max_steps
        self.trace_enabled = trace
        self.trace_limit = trace_limit
        self.trace: list[str] = []
        self.depth = 0

    def tick(self) -> None:
        self.steps += 1
        if self.steps > self.max_steps:
            raise StepLimitExceeded(f"превышен лимит шагов: {self.max_steps}")


class Function:
    """Базовый класс функции от нескольких натуральных аргументов."""

    arity: int = 0
    name: str | None = None

    def __call__(self, *args: int) -> int:
        return self.run(args, EvalContext())

    def evaluate(self, *args: int, max_steps: int = 5_000_000,
                 trace: bool = False) -> tuple[int, EvalContext]:
        """Вычислить функцию и вернуть результат вместе с контекстом."""
        ctx = EvalContext(max_steps=max_steps, trace=trace)
        return self.run(args, ctx), ctx

    def run(self, args: Sequence[int], ctx: EvalContext) -> int:
        if len(args) != self.arity:
            raise ArityError(
                f"{self}: ожидается аргументов {self.arity}, получено {len(args)}")
        for a in args:
            if not isinstance(a, int) or isinstance(a, bool) or a < 0:
                raise PRFError(f"аргумент должен быть целым числом >= 0: {a!r}")
        ctx.tick()
        ctx.depth += 1
        try:
            result = self._eval(tuple(args), ctx)
        finally:
            ctx.depth -= 1
        if ctx.trace_enabled and len(ctx.trace) < ctx.trace_limit:
            shown = ", ".join(str(a) for a in args)
            ctx.trace.append("  " * ctx.depth + f"{self}({shown}) = {result}")
        return result

    def _eval(self, args: tuple[int, ...], ctx: EvalContext) -> int:
        raise NotImplementedError

    def formula(self) -> str:
        raise NotImplementedError

    def to_dict(self) -> dict[str, Any]:
        raise NotImplementedError

    def named(self, name: str) -> "Function":
        """Задать имя функции (используется при выводе и трассировке)."""
        self.name = name
        return self

    def _with_name(self, data: dict[str, Any]) -> dict[str, Any]:
        if self.name:
            data["name"] = self.name
        return data

    def __str__(self) -> str:
        return self.name or self.formula()


class Zero(Function):
    """Функция-нуль O^n(x1..xn) = 0. При n = 0 это константа 0."""

    def __init__(self, arity: int = 1) -> None:
        if arity < 0:
            raise ArityError("арность не может быть отрицательной")
        self.arity = arity

    def _eval(self, args, ctx):
        return 0

    def formula(self) -> str:
        return "O" if self.arity == 1 else f"O^{self.arity}"

    def to_dict(self):
        return self._with_name({"type": "zero", "arity": self.arity})


class Succ(Function):
    """Функция следования S(x) = x + 1."""

    arity = 1

    def _eval(self, args, ctx):
        return args[0] + 1

    def formula(self) -> str:
        return "S"

    def to_dict(self):
        return self._with_name({"type": "succ"})


class Proj(Function):
    """Проекция I_n^i(x1..xn) = xi (нумерация с единицы)."""

    def __init__(self, n: int, i: int) -> None:
        if not 1 <= i <= n:
            raise ArityError(f"проекция I_{n}^{i} недопустима: нужно 1 <= i <= n")
        self.arity = n
        self.index = i

    def _eval(self, args, ctx):
        return args[self.index - 1]

    def formula(self) -> str:
        return f"I_{self.arity}^{self.index}"

    def to_dict(self):
        return self._with_name({"type": "proj", "n": self.arity, "i": self.index})


class Compose(Function):
    """Суперпозиция h(g1(x), ..., gk(x))."""

    def __init__(self, h: Function, gs: Sequence[Function]) -> None:
        gs = list(gs)
        if not gs:
            raise PRFError("в суперпозиции нужна хотя бы одна внутренняя функция")
        m = gs[0].arity
        if any(g.arity != m for g in gs):
            raise ArityError("внутренние функции суперпозиции имеют разную арность")
        if h.arity != len(gs):
            raise ArityError(
                f"арность внешней функции {h.arity} не равна числу внутренних {len(gs)}")
        self.h = h
        self.gs = gs
        self.arity = m

    def _eval(self, args, ctx):
        values = tuple(g.run(args, ctx) for g in self.gs)
        return self.h.run(values, ctx)

    def formula(self) -> str:
        return f"{self.h}∘({', '.join(str(g) for g in self.gs)})"

    def to_dict(self):
        return self._with_name({"type": "compose", "h": self.h.to_dict(),
                                "gs": [g.to_dict() for g in self.gs]})


class PrimRec(Function):
    """Примитивная рекурсия.

    f(x, 0)   = g(x)
    f(x, y+1) = h(x, y, f(x, y))
    """

    def __init__(self, g: Function, h: Function) -> None:
        if h.arity != g.arity + 2:
            raise ArityError(
                f"для g арности {g.arity} функция h должна иметь арность "
                f"{g.arity + 2}, а не {h.arity}")
        self.g = g
        self.h = h
        self.arity = g.arity + 1

    def _eval(self, args, ctx):
        *xs, y = args
        xs_t = tuple(xs)
        acc = self.g.run(xs_t, ctx)
        for k in range(y):
            acc = self.h.run(xs_t + (k, acc), ctx)
        return acc

    def formula(self) -> str:
        return f"Pr[{self.g}, {self.h}]"

    def to_dict(self):
        return self._with_name({"type": "primrec", "g": self.g.to_dict(),
                                "h": self.h.to_dict()})


class Mu(Function):
    """Минимизация μy[f(x, y) = 0]. Не сохраняет примитивную рекурсивность."""

    def __init__(self, f: Function) -> None:
        if f.arity < 1:
            raise ArityError("для минимизации нужна функция арности >= 1")
        self.f = f
        self.arity = f.arity - 1

    def _eval(self, args, ctx):
        y = 0
        while True:
            if self.f.run(args + (y,), ctx) == 0:
                return y
            y += 1

    def formula(self) -> str:
        return f"μ[{self.f}]"

    def to_dict(self):
        return self._with_name({"type": "mu", "f": self.f.to_dict()})


def from_dict(data: dict[str, Any]) -> Function:
    """Восстановить функцию из словаря (формат для хранения в БД)."""
    kind = data["type"]
    if kind == "zero":
        func: Function = Zero(data["arity"])
    elif kind == "succ":
        func = Succ()
    elif kind == "proj":
        func = Proj(data["n"], data["i"])
    elif kind == "compose":
        func = Compose(from_dict(data["h"]), [from_dict(g) for g in data["gs"]])
    elif kind == "primrec":
        func = PrimRec(from_dict(data["g"]), from_dict(data["h"]))
    elif kind == "mu":
        func = Mu(from_dict(data["f"]))
    else:
        raise PRFError(f"неизвестный тип узла: {kind!r}")
    if "name" in data:
        func.named(data["name"])
    return func
