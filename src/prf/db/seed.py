"""Начальное заполнение БД функциями из библиотеки."""
from __future__ import annotations

from ..core.library import LIBRARY
from ..core.prf import Function, Proj, Succ, Zero
from .repository import Repository

INFO: dict[str, tuple[str, str]] = {
    "add": ("x + y", "арифметика"),
    "mul": ("x · y", "арифметика"),
    "pow": ("x в степени y", "арифметика"),
    "pred": ("x − 1, для нуля результат 0", "арифметика"),
    "fact": ("x!", "арифметика"),
    "monus": ("усечённая разность: x − y, но не меньше 0", "арифметика"),
    "sg": ("0 при x = 0, иначе 1", "сравнение"),
    "nsg": ("1 при x = 0, иначе 0", "сравнение"),
    "absdiff": ("|x − y|", "сравнение"),
    "eq": ("1, если x = y, иначе 0", "сравнение"),
    "leq": ("1, если x ≤ y, иначе 0", "сравнение"),
    "min": ("меньшее из x и y", "сравнение"),
    "max": ("большее из x и y", "сравнение"),
    "mod": ("остаток от деления x на y (при y = 0 результат 0)", "теория чисел"),
    "div": ("целая часть x / y (при y = 0 результат 0)", "теория чисел"),
    "divisor_count": ("число делителей n", "теория чисел"),
    "is_prime": ("1, если n простое, иначе 0", "теория чисел"),
    "cantor_pair": ("канторовская нумерация пары (x, y)", "кодирование"),
}


BASE_FUNCTIONS: dict[str, tuple[Function, str, str]] = {
    "S": (Succ(), "функция следования: x + 1", "базовая"),
    "O": (Zero(1), "нуль-функция: всегда 0", "базовая"),
    "I_1^1": (Proj(1, 1), "проекция: единственный аргумент (тождественная функция)", "базовая"),
    "I_2^1": (Proj(2, 1), "проекция: первый из двух аргументов", "базовая"),
    "I_2^2": (Proj(2, 2), "проекция: второй из двух аргументов", "базовая"),
    "I_3^1": (Proj(3, 1), "проекция: первый из трёх аргументов", "базовая"),
    "I_3^2": (Proj(3, 2), "проекция: второй из трёх аргументов", "базовая"),
    "I_3^3": (Proj(3, 3), "проекция: третий из трёх аргументов", "базовая"),
}


def seed_if_empty(repository: Repository) -> int:
    """Добавить библиотечные функции, если в БД ещё нет ни одной (даже удалённой).

    Возвращает число добавленных функций.
    """
    if repository.count_functions(include_deleted=True) > 0:
        return 0
    added = 0
    for name, (function, description, category) in BASE_FUNCTIONS.items():
        repository.add_function(name, function, description,
                                tags=["библиотека", category])
        added += 1
    for name, function in LIBRARY.items():
        description, category = INFO.get(name, ("", "прочее"))
        repository.add_function(name, function, description,
                                tags=["библиотека", category])
        added += 1
    return added
