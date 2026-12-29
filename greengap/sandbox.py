"""Tries a proposed diff on a copy of the file in memory. Nothing is written, and no code is run."""

import ast
import json
import re
import tomllib

import yaml

from .extractors.common import hunks

PARSERS = {
    "py": ast.parse,
    "json": json.loads,
    "yaml": lambda text: list(yaml.safe_load_all(text)),
    "yml": lambda text: list(yaml.safe_load_all(text)),
    "toml": tomllib.loads,
}


def apply_diff(diff, text):
    """The text after the diff, or None if a part of the diff does not match the text in exactly one place."""
    for hunk in hunks(diff.split("\n")):
        old = "\n".join(x[1:] for x in hunk if x[:1] in ("-", " ", ""))
        new = "\n".join(x[1:] for x in hunk if x[:1] in ("+", " ", ""))
        if not old.strip() or len(re.findall(rf"(?m)^{re.escape(old)}$", text)) != 1:
            return None
        text = re.sub(rf"(?m)^{re.escape(old)}$", lambda _: new, text, count=1)
    return text


def try_on_copy(diff, path, text):
    """[{"check", "passed", "detail"}] for a diff and the current text of the file that it edits."""
    if text is None:
        return [_result("applies", False, "The incident data does not hold the current file, so this was not tried.")]
    after = apply_diff(diff, text)
    if after is None:
        return [_result("applies", False, f"The diff does not fit the current {path}.")]
    results = [_result("applies", True, f"The diff fits the current {path} in exactly one place.")]
    parse = PARSERS.get(path.lower().rsplit(".", 1)[-1])
    if parse:
        problem = _problem(parse, after)
        results.append(
            _result("valid", not problem, problem or "The file can still be read after the change.")
            if not _problem(parse, text)
            else _result("valid", False, "The current file cannot be read, so the change could not be checked.")
        )
    return results


def _result(check, passed, detail):
    return {"check": check, "passed": passed, "detail": detail}


def _problem(parse, text):
    try:
        parse(text)
    except (ValueError, SyntaxError, RecursionError, MemoryError, yaml.YAMLError) as error:
        return f"The file could not be read after the change: {str(error).splitlines()[0][:160]}"
    return None
