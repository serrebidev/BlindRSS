# Copyright (c) serrebidev and contributors
# This file is part of BlindRSS
# SPDX-License-Identifier: MIT

"""A message must be given every placeholder it contains, or showing it raises KeyError."""
import ast
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _names(text):
    return {
        field.split(".")[0].split("[")[0]
        for _literal, field, _spec, _conversion in string.Formatter().parse(text)
        if field
    }


def _missing_placeholders(source):
    for call in ast.walk(ast.parse(source)):
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "format"):
            continue
        message = call.func.value
        if not (isinstance(message, ast.Call) and getattr(message.func, "id", "") in ("_", "ngettext")):
            continue
        given = {keyword.arg for keyword in call.keywords}
        if call.args or None in given:  # positional or **kwargs: not decidable here
            continue
        for argument in message.args[:2]:
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                missing = _names(argument.value) - given
                if missing:
                    yield call.lineno, argument.value, sorted(missing)


def test_every_translated_message_gets_its_placeholders():
    files = [ROOT / "main.py"]
    for folder in ("core", "gui", "providers"):
        files.extend(sorted((ROOT / folder).rglob("*.py")))
    problems = [
        (path.relative_to(ROOT).as_posix(), *problem)
        for path in files
        for problem in _missing_placeholders(path.read_text(encoding="utf-8-sig"))
    ]
    assert problems == []
