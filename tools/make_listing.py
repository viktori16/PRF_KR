"""Подготовка листинга для отчёта: убирает комментарии и docstring.

Использование:
    python tools/make_listing.py src/prf/core/prf.py src/prf/core/urm.py > listing.txt
"""
from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
from pathlib import Path


def strip_source(source: str) -> str:
    tree = ast.parse(source)
    skip: set[int] = set()
    replace: dict[int, str] = {}
    lines = source.splitlines()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef)):
            continue
        body = node.body
        first = body[0] if body else None
        if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
                and isinstance(first.value.value, str)):
            span = range(first.lineno, first.end_lineno + 1)
            if len(body) == 1 and not isinstance(node, ast.Module):
                indent = " " * first.col_offset
                replace[first.lineno] = indent + "pass"
                skip.update(list(span)[1:])
            else:
                skip.update(span)

    comment_cols: dict[int, int] = {}
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type == tokenize.COMMENT:
            comment_cols[tok.start[0]] = tok.start[1]

    out: list[str] = []
    for number, line in enumerate(lines, start=1):
        if number in skip:
            continue
        if number in replace:
            line = replace[number]
        if number in comment_cols:
            line = line[:comment_cols[number]].rstrip()
            if not line.strip():
                continue
        out.append(line)
    text = re.sub(r"\n{4,}", "\n\n\n", "\n".join(out)).strip("\n") + "\n"
    ast.parse(text)
    return text


def main(paths: list[str]) -> None:
    for path in paths:
        print(f"=== {path} ===")
        print(strip_source(Path(path).read_text(encoding="utf-8")))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
