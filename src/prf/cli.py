"""Консольный интерфейс: те же возможности без окна (для Docker и скриптов).

Примеры:
    python -m prf.cli list
    python -m prf.cli run add 4 3 --model turing --trace
    python -m prf.cli compare add 4 3
    python -m prf.cli history
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from typing import TextIO

from .app.service import AppService, UserError, format_args, format_seconds
from .db import Database, Repository, default_db_path
from .db.log_handler import attach_db_logging
from .db.seed import seed_if_empty
from .logger import setup_logging

MODEL_ALIASES = {
    "prf": "ПРФ", "прф": "ПРФ",
    "urm": "URM",
    "turing": "Тьюринг", "тьюринг": "Тьюринг",
    "post": "Пост", "пост": "Пост",
}


def model_name(text: str) -> str:
    try:
        return MODEL_ALIASES[text.strip().lower()]
    except KeyError:
        raise argparse.ArgumentTypeError(
            f"неизвестная модель «{text}», доступны: prf, urm, turing, post") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="prf", description="Курсовая: примитивно рекурсивные функции (консоль)")
    sub = parser.add_subparsers(dest="command", required=True)

    listing = sub.add_parser("list", help="показать функции библиотеки")
    listing.add_argument("--tag", help="только функции с этой меткой")

    run = sub.add_parser("run", help="вычислить функцию в выбранной модели")
    run.add_argument("name")
    run.add_argument("args", nargs="*", type=int)
    run.add_argument("--model", type=model_name, default="ПРФ",
                     help="prf, urm, turing или post (по умолчанию prf)")
    run.add_argument("--trace", action="store_true", help="показать пошаговый ход")

    compare = sub.add_parser("compare", help="вычислить во всех доступных моделях")
    compare.add_argument("name")
    compare.add_argument("args", nargs="*", type=int)

    history = sub.add_parser("history", help="история вычислений")
    history.add_argument("--limit", type=int, default=20)

    delete = sub.add_parser("delete", help="мягко удалить функцию")
    delete.add_argument("name")

    sub.add_parser("restore", help="восстановить последнюю удалённую функцию")
    return parser


def _cmd_list(service: AppService, args, out: TextIO) -> int:
    functions = service.functions(tag=args.tag)
    for stored in functions:
        arity = stored.build().arity
        print(f"{stored.name:<14} арность {arity}  [{', '.join(stored.tags)}]  "
              f"{stored.description}", file=out)
    print(f"Всего функций: {len(functions)}", file=out)
    return 0


def _cmd_run(service: AppService, args, out: TextIO) -> int:
    stored = service.get_by_name(args.name)
    values = service.parse_args(" ".join(str(a) for a in args.args),
                                stored.build().arity)
    outcome = service.run(stored, args.model, values)
    print(f"{stored.name}({format_args(values)}) = {outcome.result}   "
          f"[{outcome.model}, шагов: {outcome.steps}, "
          f"{format_seconds(outcome.seconds)}]", file=out)
    if args.trace:
        for frame in outcome.frames:
            tape = f"   {frame.tape}" if frame.tape else ""
            print(f"  {frame.label}{tape}", file=out)
    return 0


def _cmd_compare(service: AppService, args, out: TextIO) -> int:
    stored = service.get_by_name(args.name)
    values = service.parse_args(" ".join(str(a) for a in args.args),
                                stored.build().arity)
    runs = service.compare(stored, values)
    print(f"{stored.name}({format_args(values)})", file=out)
    print(f"{'Модель':<10}{'Результат':>10}{'Шаги':>10}{'Время':>14}", file=out)
    for run in runs:
        print(f"{run.model:<10}{run.result:>10}{run.steps:>10}"
              f"{format_seconds(run.seconds):>14}", file=out)
    agree = len({run.result for run in runs}) == 1
    print("Все модели дали одинаковый результат" if agree
          else "Результаты моделей различаются!", file=out)
    return 0


def _cmd_history(service: AppService, args, out: TextIO) -> int:
    runs = service.history(limit=args.limit)
    for run in runs:
        stamp = run.created_at.replace("T", " ").replace("+00:00", "")
        print(f"{stamp}  {run.function_name}({format_args(run.args)}) = {run.result}  "
              f"[{run.model}, шагов: {run.steps}]", file=out)
    if not runs:
        print("История пуста", file=out)
    return 0


def _cmd_delete(service: AppService, args, out: TextIO) -> int:
    stored = service.get_by_name(args.name)
    service.delete_function(stored.id)
    print(f"Удалена «{stored.name}» (вернуть: restore)", file=out)
    return 0


def _cmd_restore(service: AppService, args, out: TextIO) -> int:
    stored = service.restore_last()
    print(f"Восстановлена «{stored.name}»" if stored else "Удалённых функций нет",
          file=out)
    return 0


COMMANDS = {
    "list": _cmd_list, "run": _cmd_run, "compare": _cmd_compare,
    "history": _cmd_history, "delete": _cmd_delete, "restore": _cmd_restore,
}


def main(argv: list[str] | None = None, repository: Repository | None = None,
         stdout: TextIO | None = None, stderr: TextIO | None = None) -> int:
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    args = build_parser().parse_args(argv)
    if repository is None:
        setup_logging(os.environ.get("PRF_LOG_DIR", "logs"),
                      console_level=logging.WARNING)
        repository = Repository(Database(default_db_path()))
        attach_db_logging(repository)
        seed_if_empty(repository)
    service = AppService(repository)
    try:
        return COMMANDS[args.command](service, args, out)
    except UserError as exc:
        print(f"Ошибка: {exc}", file=err)
        return 1


if __name__ == "__main__":
    sys.exit(main())
