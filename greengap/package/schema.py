"""The incident package. These models are the JSON schema; `python -m greengap.package.schema` rewrites schema.json."""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..agent.diagnosis import Event, Hypothesis, Link, RootCause, Symptom
from ..evidence.store import Evidence
from ..remediate import Remediation

SCHEMA_VERSION = "1.0"
OPTIONS = ("APPROVE", "REJECT", "REQUEST_MORE_INVESTIGATION")
Decision = Literal["APPROVE", "REJECT", "REQUEST_MORE_INVESTIGATION"]
Fit = Literal["yes", "no", "unknown"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Run(Strict):
    mode: Literal["live", "replay", "no_llm"]
    provider: str
    model: str | None
    temperature: float
    seed: int | None
    reasoning_effort: str | None
    prompt_versions: dict[str, int | str]
    decided_by: Literal["model", "rules", "rules and model"]
    note: str
    provider_switches: list[str]
    recorded: dict | None


class Sign(Strict):
    text: str
    evidence: list[str]


class Summary(Strict):
    one_line: str = Field(min_length=1)
    is_real_incident: bool | None  # None when the data cannot tell
    failure_domain: str
    severity: str
    severity_justification: str
    first_affected_component: str | None
    onset: str | None
    recommended_decision: Decision


class Triage(Strict):
    real_signs: list[Sign]
    false_alarm_signs: list[Sign]
    notes: list[str]
    domain_scores: dict[str, int]


class AlertGroup(Strict):
    alerts: list[str]
    components: list[str]
    messages: list[str]
    first: str
    last: str
    duplicates: int
    auto_resolved: bool
    evidence: list[str]


class ChangeFit(Strict):
    location: Fit
    timing: Fit
    size: Fit


class Change(Strict):
    id: str
    ts: str
    type: str
    components: list[str]
    summary: str
    fit: ChangeFit
    verdict: Literal["prime_suspect", "cleared", "unknown"]
    reason: str
    evidence: list[str]


class Loopback(Strict):
    step: int
    reason: str
    what_changed: str


class OtherFault(Strict):
    component: str
    change_id: str | None
    text: str
    evidence: list[str]
    fix: str = ""  # NOT APPLIED, like every other draft
    proposed_diff: str | None = None


class Diagnosis(Strict):
    status: Literal["confirmed", "insufficient_evidence"]
    root_cause: RootCause | None
    symptoms: list[Symptom]
    causal_chain: list[Link]
    other_faults: list[OtherFault] = []  # further faults at other steps, each with its own cause
    confidence: Literal["Low", "Medium", "High"]
    confidence_rule_trace: list[str]
    independent_sources: list[str]
    unexplained_pct: float
    uncertainties: list[str]
    could_not_check: list[str]


class Flag(Strict):
    source: str
    line: int
    pattern: str
    text: str


class FileRead(Strict):
    path: str
    status: Literal["read", "partial", "not read", "left out"]
    reason: str


class Proof(Strict):
    bundle_hash_before: str
    bundle_hash_after: str
    unchanged: bool
    attempted_writes: list


class Usage(Strict):
    llm_calls: int
    tool_calls: int
    tokens_in: int
    tokens_out: int
    agent_seconds: float
    wall_clock_s: float


class Choice(Strict):
    options: list[Decision] = list(OPTIONS)
    chosen: None = None  # a human's choice is stored in out/decisions/, never here


class Package(Strict):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    incident_id: str
    generated_at: str
    greengap_version: str
    run: Run
    summary: Summary
    triage: Triage
    alerts_grouped: list[AlertGroup]
    ledger: dict
    changes: list[Change]
    hypotheses: list[Hypothesis]
    loopbacks: list[Loopback]
    timeline: list[Event]
    diagnosis: Diagnosis
    remediation: Remediation
    guard_results: list[dict]
    removed_claims: list
    security_flags: list[Flag]
    masking_summary: dict[str, int]
    readonly_proof: Proof
    files_checked: list[FileRead] = []  # every file in the incident folder, and whether all of it was read
    usage: Usage
    evidence: list[Evidence]
    decision: Choice = Choice()

    @model_validator(mode="after")
    def _evidence_exists(self):
        known, cited = {e.id for e in self.evidence}, set()

        def walk(node):
            if isinstance(node, dict):
                for key, value in node.items():
                    if key in ("evidence", "evidence_for", "evidence_against"):
                        cited.update(value)
                    else:
                        walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(self.model_dump(exclude={"evidence", "ledger"}))
        if missing := sorted(cited - known):
            raise ValueError(f"these evidence IDs do not exist: {', '.join(missing[:5])}")
        return self


def schema_text():
    return json.dumps(Package.model_json_schema(), indent=2) + "\n"


SCHEMA_FILE = Path(__file__).with_name("schema.json")

if __name__ == "__main__":
    SCHEMA_FILE.write_text(schema_text(), encoding="utf-8")
