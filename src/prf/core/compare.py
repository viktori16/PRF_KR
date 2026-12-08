"""Сравнение моделей вычислений на одной функции и одних входах."""
from __future__ import annotations

import time
from dataclasses import dataclass

from . import post, turing, urm
from .compiler import compile_prf
from .library import LIBRARY
from .machine_programs import POST_PROGRAMS, TURING_PROGRAMS
from .prf import Function, Proj, Succ, Zero


@dataclass(frozen=True)
class ModelRun:
    model: str
    result: int
    steps: int
    seconds: float


MACHINE_FUNCTIONS: dict[str, Function] = {
    "S": Succ(),
    "O": Zero(1),
    "pred": LIBRARY["pred"],
    "add": LIBRARY["add"],
    "I_2^1": Proj(2, 1),
    "I_2^2": Proj(2, 2),
}


def run_prf(f: Function, args: tuple[int, ...], max_steps: int) -> ModelRun:
    start = time.perf_counter()
    result, ctx = f.evaluate(*args, max_steps=max_steps)
    return ModelRun("ПРФ", result, ctx.steps, time.perf_counter() - start)


def run_urm(f: Function, args: tuple[int, ...], max_steps: int) -> ModelRun:
    program = compile_prf(f)
    start = time.perf_counter()
    outcome = urm.run(program, args, max_steps=max_steps)
    return ModelRun("URM", outcome.result, outcome.steps, time.perf_counter() - start)


def run_turing(name: str, args: tuple[int, ...], max_steps: int) -> ModelRun:
    program = turing.parse(TURING_PROGRAMS[name])
    start = time.perf_counter()
    outcome = turing.run(program, args, max_steps=max_steps)
    return ModelRun("Тьюринг", outcome.result, outcome.steps,
                    time.perf_counter() - start)


def run_post(name: str, args: tuple[int, ...], max_steps: int) -> ModelRun:
    program = post.parse(POST_PROGRAMS[name])
    start = time.perf_counter()
    outcome = post.run(program, args, max_steps=max_steps)
    return ModelRun("Пост", outcome.result, outcome.steps, time.perf_counter() - start)


def compare(f: Function, args: tuple[int, ...],
            max_steps: int = 5_000_000) -> list[ModelRun]:
    """Вычислить f(args) в ПРФ и в URM (компиляция выполняется автоматически)."""
    return [run_prf(f, args, max_steps), run_urm(f, args, max_steps)]


def compare_all(name: str, args: tuple[int, ...],
                max_steps: int = 5_000_000) -> list[ModelRun]:
    """Вычислить функцию с готовыми программами во всех четырёх моделях."""
    f = MACHINE_FUNCTIONS[name]
    return [
        run_prf(f, args, max_steps),
        run_urm(f, args, max_steps),
        run_turing(name, args, max_steps),
        run_post(name, args, max_steps),
    ]
