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
    # compose checks the syntax without building values, so a tag such as !Ref is fine
    "yaml": lambda text: list(yaml.compose_all(text, yaml.SafeLoader)),
    "yml": lambda text: list(yaml.compose_all(text, yaml.SafeLoader)),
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
    if path.lower().rsplit(".", 1)[-1] not in PARSERS:
        return results
    before, problem = read_problem(path, text), read_problem(path, after)
    if before and problem:  # a template, for example, which this parser never could read
        results[0]["detail"] += " Its syntax was not checked, because the current file cannot be read either."
    elif problem:
        results.append(_result("valid", False, f"The file could not be read after the change: {problem}"))
    else:
        results.append(_result("valid", True, "The file can be read after the change."))
    return results


def _result(check, passed, detail):
    return {"check": check, "passed": passed, "detail": detail}


def read_problem(path, text):
    """Why the text is not valid for the type of its file, or None. An unknown type has no problem."""
    try:
        PARSERS.get(path.lower().rsplit(".", 1)[-1], str)(text)
    except (ValueError, SyntaxError, RecursionError, MemoryError, yaml.YAMLError) as error:
        return (str(error).splitlines() or [type(error).__name__])[0][:160]
    return None
