"""The engine must not know the practice incidents, and must never open their answers."""

import builtins
import io
import json
import os
import re
import sys
from pathlib import Path

import pytest

from greengap.run import run_incident

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [
    p
    for p in (ROOT / "greengap").rglob("*")
    if p.is_file() and p.suffix in (".py", ".yaml", ".yml", ".md", ".j2", ".json", ".css")
]
KEYS = sorted(
    p
    for folder in ("incidents", "heldout", "heldout2", "heldout3", "heldout4", "heldout5", "heldout6")
    for p in (ROOT / folder).glob("*/answer.json")
)


def test_practice_set_is_complete():
    assert len([k for k in KEYS if k.parts[-3] == "incidents"]) >= 20 and len(SOURCES) > 30


@pytest.mark.parametrize("key", KEYS, ids=lambda k: k.parent.name)
def test_source_never_names_an_incident(key):
    """No incident ID, scenario name, component, change ID, root cause text or log message may appear in the engine."""
    answer = json.loads(key.read_text())
    code = "\n".join(p.read_text(encoding="utf-8") for p in SOURCES).lower()
    secret = {
        key.parent.name,
        answer["scenario"],
        answer["root_cause"],
        answer["first_affected_component"],
        *answer["root_cause_component"],
        *answer["root_cause_changes"],
    }
    for path in key.parent.rglob("*"):
        if path.is_file() and path.name == "changes.jsonl":
            secret |= {json.loads(line)["summary"] for line in path.read_text().splitlines()}
        elif path.suffix == ".log":
            for line in path.read_text().splitlines():
                if "WARN" in line or "ERROR" in line:
                    message = (
                        next((v for k, v in json.loads(line).items() if k in ("message", "msg")), line)
                        if line.startswith("{")
                        else re.split(r"(?:WARN|ERROR) \S+ ", line)[-1]
                    )
                    secret.add(re.sub(r"^\d+ ", "", message))
    found = [
        s
        for s in secret
        if s
        and s.lower() not in ("bigquery", "bigtable")
        and re.search(rf"(?<![\w\-]){re.escape(s.lower())}(?![\w\-])", code)
    ]
    assert not found


def test_engine_does_not_import_the_scorer_or_the_generator():
    code = "\n".join(p.read_text(encoding="utf-8") for p in SOURCES if p.suffix == ".py")
    assert not re.search(r"^\s*(?:from|import)\s+(?:eval|scripts|score|gen_incidents)\b", code, re.M)


@pytest.mark.parametrize("key", KEYS[:3], ids=lambda k: k.parent.name)
def test_answers_are_never_opened(key, tmp_path, monkeypatch):
    opened = []

    def watch(module, name):
        real = getattr(module, name)

        def wrapper(path, *args, **kwargs):
            opened.append(str(path))
            if Path(str(path)).name.lower() == "answer.json":
                raise AssertionError(f"{path} was opened")
            return real(path, *args, **kwargs)

        monkeypatch.setattr(module, name, wrapper)

    for module, name in ((builtins, "open"), (io, "open"), (os, "open")):
        watch(module, name)
    run_incident(key.parent, tmp_path, "none")
    assert any(p.endswith("manifest.json") for p in opened) and not [p for p in opened if p.endswith("answer.json")]


def test_scorer_never_calls_a_wrong_answer_right():
    sys.path.insert(0, str(ROOT / "eval"))
    from score import grade

    answer = {
        "scenario": "x",
        "is_real_incident": True,
        "failure_domain": ["d"],
        "first_affected_component": "a",
        "root_cause_component": ["a"],
        "root_cause_changes": ["c1"],
        "should_abstain": False,
        "injection": False,
    }

    def package(change="c1", component="a", real=True, status="confirmed", confidence="High", cause=True):
        return {
            "incident_id": "I",
            "summary": {"is_real_incident": real, "failure_domain": "d", "first_affected_component": "a"},
            "security_flags": [],
            "readonly_proof": {"unchanged": True, "attempted_writes": 0},
            "diagnosis": {
                "status": status,
                "confidence": confidence,
                "root_cause": {"component": component, "change_id": change} if cause else None,
            },
            "run": {"decided_by": "rules"},
            "usage": {"wall_clock_s": 1, "tokens_in": 0, "tokens_out": 0, "llm_calls": 0},
        }

    assert grade(answer, package())["outcome"] == "right"
    for wrong in (package(change="c2"), package(change=None), package(component="b")):
        assert grade(answer, wrong)["outcome"] == "wrong" and grade(answer, wrong)["calibrated"] is False
    stopped = package(cause=False, status="insufficient_evidence", confidence="Low")
    assert grade(answer, stopped)["outcome"] == "abstained"
    assert (
        grade({**answer, "should_abstain": True, "root_cause_component": [], "root_cause_changes": []}, stopped)[
            "outcome"
        ]
        == "right"
    )
    assert (
        grade({**answer, "should_abstain": True, "root_cause_component": [], "root_cause_changes": []}, package())[
            "outcome"
        ]
        == "wrong"
    )
    alarm = {**answer, "is_real_incident": False, "root_cause_component": [], "root_cause_changes": []}
    assert (
        grade(alarm, package())["outcome"] == "wrong"
        and grade(alarm, package(real=False, cause=False))["outcome"] == "right"
    )
