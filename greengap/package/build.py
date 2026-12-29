"""Puts the results of one run into the incident package."""

import re
from datetime import datetime, timezone

from .. import __version__
from ..extractors.common import show
from ..triage import impact

MISSING = "Missing data: "


def build(cards, verdict, outcome, run, usage, hash_after):
    """Return the package as plain data. The caller masks and validates it."""
    bundle, diagnosis, confidence = cards.bundle, outcome.diagnosis, outcome.confidence
    questions = outcome.open_questions
    not_cleared = [
        f"Change {c['id']} could not be cleared or confirmed: {c['reason']}"
        for c in cards.changes
        if c["verdict"] == "unknown"
    ]
    return {
        "incident_id": bundle.incident_id,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "greengap_version": __version__,
        "run": run,
        "summary": {
            "one_line": one_line(cards, verdict, diagnosis, confidence["level"]),
            "is_real_incident": {"real_incident": True, "false_alarm": False}.get(verdict["status"]),
            "failure_domain": verdict["domain"],
            "severity": verdict["severity"],
            "severity_justification": verdict["severity_justification"],
            "first_affected_component": verdict["first_affected_component"],
            "onset": verdict["onset"],
            "recommended_decision": outcome.remediation.recommended_decision,
        },
        "triage": {k: verdict[k] for k in ("real_signs", "false_alarm_signs", "notes", "domain_scores")},
        "alerts_grouped": [
            {
                **{k: g[k] for k in ("alerts", "components", "messages", "duplicates", "auto_resolved")},
                "first": show(g["first"]),
                "last": show(g["last"]),
                "evidence": [cards.ids["alert", i]],
            }
            for i, g in enumerate(cards.alerts)
        ],
        "ledger": cards.ledger.to_dict(),
        "changes": [
            {
                **{k: c[k] for k in ("id", "type", "components", "summary", "fit", "verdict", "reason")},
                "ts": show(c["ts"]),
                "evidence": [cards.ids["change", c["id"]]],
            }
            for c in cards.changes
        ],
        **{k: v for k, v in diagnosis.model_dump(by_alias=True).items() if k in ("hypotheses", "timeline")},
        "loopbacks": outcome.loopbacks,
        "diagnosis": {
            "status": "insufficient_evidence" if confidence["abstain"] else "confirmed",
            **{
                k: v
                for k, v in diagnosis.model_dump(by_alias=True).items()
                if k in ("root_cause", "symptoms", "causal_chain")
            },
            "other_faults": [{k: v for k, v in o.items() if k != "kind"} for o in cards.others],
            "confidence": confidence["level"],
            "confidence_rule_trace": confidence["rule_trace"],
            "independent_sources": confidence["sources"],
            "unexplained_pct": confidence["unexplained_pct"],
            "uncertainties": [q for q in questions if not q.startswith(MISSING)],
            "could_not_check": [q.removeprefix(MISSING) for q in questions if q.startswith(MISSING)] + not_cleared,
        },
        "remediation": outcome.remediation.model_dump(),
        "guard_results": outcome.guard_results,
        "removed_claims": outcome.removed_claims,
        "security_flags": bundle.security_flags,
        "readonly_proof": {
            "bundle_hash_before": bundle.hash_before,
            "bundle_hash_after": hash_after,
            "unchanged": hash_after == bundle.hash_before,
            "attempted_writes": outcome.attempted_writes,
        },
        "files_checked": bundle.reading,
        "usage": usage,
        "evidence": [e.model_dump() for e in cards.store.list()],
    }


def one_line(cards, verdict, diagnosis, confidence):
    """One sentence on the effect and one on the cause, both taken from the data and not from the model."""
    if verdict["status"] == "false_alarm" and not diagnosis.root_cause:
        return f"False alarm: {'; '.join(s['text'] for s in verdict['false_alarm_signs'][:2])}."
    first, unit = cards.ledger.first, str(cards.bundle.business.get("unit") or "records").replace("_", " ")
    affected, _, _ = impact(cards)
    if first and first.status == "zero_output_job_failed":
        effect = f"Job {first.name} failed and delivered nothing"
    elif first:
        surplus = first.status == "excess"
        of = f" of {first.n_in}" if affected == first.abnormal and first.n_in and not surplus else ""
        effect = (
            f"{affected}{of} {'extra ' if surplus else ''}{unit} "
            f"{'appeared' if surplus else 'went missing'}{' at' if affected == first.abnormal else ', first at'} "
            f"{first.name}"
        )
    elif verdict["real_signs"]:
        effect = re.sub(r"^new\b", "New", verdict["real_signs"][0]["text"])
    else:
        return "The data does not show whether this is a real incident."
    cause = diagnosis.root_cause
    if not cause:
        return f"{effect}. The cause is not established."
    change = next((c for c in cards.changes if c["id"] == cause.change_id), None)
    return f"{effect}. {'Suspected cause' if confidence == 'Low' else 'Cause'}: " + (
        f"change {change['id']}, {change['summary']}" if change else f"{cause.component}, {cause.mechanism}"
    )
