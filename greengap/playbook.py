"""Loads the playbooks. Each failure class is one YAML file, and adding a class needs no code change."""

import re
from functools import cache
from pathlib import Path
from string import Formatter
from typing import Annotated, Literal

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

FixType = Literal["code", "configuration", "infrastructure", "permission", "data correction", "waiting", "escalation"]
PLACEHOLDERS = {"component", "step", "change", "lateness_now", "lateness_needed"}


def _regex(text):
    try:
        re.compile(text)
    except re.error as error:
        raise ValueError(f"not a valid regular expression: {error}") from None
    return text


def _template(text):
    unknown = {name for _, name, _, _ in Formatter().parse(text) if name is not None} - PLACEHOLDERS
    if unknown:
        raise ValueError(f"unknown placeholder {', '.join(sorted(unknown))}. Known: {', '.join(sorted(PLACEHOLDERS))}")
    return text


Regex = Annotated[str, AfterValidator(_regex)]
Template = Annotated[str, Field(min_length=1), AfterValidator(_template)]
Templates = Annotated[list[Template], Field(min_length=1)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Signals(Strict):
    keywords: list[Regex] = []
    change_types: list[str] = []
    file_patterns: list[Regex] = []  # files that the confirmed change edits
    ledger_statuses: list[str] = []
    observations: list[str] = []


class Fix(Strict):
    """Used when every condition holds and every placeholder has a value. The first match in the file wins."""

    when: Regex | None = None  # must match the text of the change or the error
    when_change: bool = False  # the root cause must be a change that can be undone
    ledger: list[str] = []  # one of these must hold at the first abnormal step
    observation: str | None = None
    type: FixType
    summary: Template
    risks: Templates


class Playbook(Strict):
    name: str
    version: int
    symptom_only: bool = False  # its signals describe the effect, so a clear match in another class wins
    signals: Signals
    checklist: Annotated[list[str], Field(min_length=1)]
    typical_evidence: Annotated[list[str], Field(min_length=1)]
    fixes: Annotated[list[Fix], Field(min_length=1)]
    validation: Templates
    rollback: Templates


@cache
def playbooks(folder=Path(__file__).parent / "playbooks"):
    books = {}
    for path in sorted(folder.glob("*.yaml")):
        try:
            book = Playbook.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        except (ValueError, yaml.YAMLError) as error:
            raise ValueError(f"playbook {path.name}: {error}") from None
        books[book.name] = book
    return books
