"""Confidence from fixed rules. The model's own rating is never read."""

from ..extractors.changes import connected
from ..security.injection import scan
from .claims import main_hypothesis, support

LEVELS = ("Low", "Medium", "High")
# These describe the symptom, or are worked out from other evidence, so they prove nothing on their own
NOT_INDEPENDENT = {"SIGNAL", "ALERT", "LINEAGE", "PAST", "LATE", "SLA"}
SECTION_SOURCE = {
    "logs": "logs",
    "code": "code and config",
    "changes": "changes",
    "metrics": "metrics",
    "runs": "run records",
}
KIND_SOURCE = {
    "LEDGER": "run records",
    "RUN": "run records",
    "CHANGE": "changes",
    "METRIC": "metrics",
    "ERROR": "logs",
    "LOG": "logs",
    "CODE": "code and config",
    "CALENDAR": "calendar",
}


def source_type(item, bundle):
    """Where evidence really comes from. A ledger built from a log is log evidence, not a second source."""
    if item.kind in NOT_INDEPENDENT:
        return None
    if item.kind == "CALENDAR":
        return "calendar"
    section = next((f.section for f in bundle.files if f.path == item.path), None)
    return SECTION_SOURCE.get(section) or KIND_SOURCE.get(item.kind, "documents")


def rate(diagnosis, cards, guard_results, config):
    rules, trace = config["confidence"], []
    main = main_hypothesis(diagnosis)
    if not main:
        return {
            "level": "Low",
            "abstain": True,
            "sources": [],
            "unexplained_pct": cards.ledger.unexplained_pct(),
            "rule_trace": ["No hypothesis is confirmed, so GreenGap abstains and asks for more investigation."],
        }
    items = [cards.store.get(i) for i in support(diagnosis)]
    sources = sorted({s for s in (source_type(i, cards.bundle) for i in items) if s})
    ledger, level, cap = cards.ledger, 0, 2

    def limit(value, reason):
        nonlocal cap
        cap = min(cap, value)
        trace.append(f"Limit {LEVELS[value]}: {reason}.")

    trace.append("Start at Low.")
    confirmed = {i for h in diagnosis.confirmed for i in h.evidence_for} | set(support(diagnosis))
    credited = [c for c in cards.changes if cards.ids["change", c["id"]] in confirmed and c["verdict"] != "cleared"]
    pct = ledger.unexplained_pct(sum(c["explains_unlogged"] for c in credited))
    cause = diagnosis.root_cause
    change = next((c for c in cards.changes if cause and c["id"] == cause.change_id), None) or next(
        (c for c in credited), None
    )
    failed = [g["guard"] for g in guard_results if not g["passed"]]
    against = bool(main.evidence_against)
    rival = [
        c["id"]
        for c in cards.changes
        if c["verdict"] == "prime_suspect"
        and c not in credited
        and cards.ids["change", c["id"]]
        not in {
            i for h in diagnosis.hypotheses if h.status == "rejected" for i in (*h.evidence_for, *h.evidence_against)
        }
    ]

    if len(sources) >= 2:
        level = 1
        trace.append(f"Raise to Medium: {len(sources)} independent source types agree ({', '.join(sources)}).")
    else:
        limit(0, f"only {len(sources)} independent source type supports it ({', '.join(sources) or 'none'})")

    if change and not connected(change):
        limit(0, f"no log line, count or edited line connects change {change['id']} to the effect")
    if change and change.get("judged"):
        limit(1, f"a model, and not a count or a log line, connects change {change['id']} to the effect")
    if change and change["fit"]["timing"] != "yes":
        limit(1, f"it is not shown that the trouble began right after change {change['id']}")
    if missed := [r["path"] for r in cards.bundle.reading if r["status"] in ("partial", "not read")]:
        limit(1, f"{len(missed)} file(s) were not read in full ({', '.join(missed[:3])})")
    clean = not against and not failed and not rival and not missed
    if ledger.status == "divergent":
        if pct <= rules["max_unexplained_pct_for_high"]:
            trace.append(f"The ledger explains the loss: {pct:g}% is unexplained.")
        elif change and change["link"]:
            limit(
                1,
                (
                    f"{pct:g}% of the affected records are unexplained, although change {change['id']} edits a line "
                    f"that can cause this"
                ),
            )
        elif pct > rules["max_unexplained_pct_for_medium"]:
            limit(0, f"{pct:g}% of the affected records are unexplained")
        else:
            limit(1, f"{pct:g}% of the affected records are unexplained")
        if not change or change["fit"]["size"] != "yes":
            limit(1, "nothing shows that a change is large enough to explain the loss")
        elif change["verdict"] != "prime_suspect":
            missing = [k for k, v in change["fit"].items() if v != "yes"]
            limit(1, f"for change {change['id']}, {' and '.join(missing)} could not be established")
        elif level and clean and pct <= rules["max_unexplained_pct_for_high"]:
            level = 2
            trace.append(f"Raise to High: change {change['id']} fits on location, timing and size.")
    elif ledger.status == "unavailable":
        limit(1, "there are not enough record counts to build a ledger")
    elif len(sources) >= 3 and clean:
        level = 2
        trace.append(
            (
                "Raise to High: no records are missing from the ledger, three independent source types agree, and "
                "nothing contradicts them."
            )
        )
    else:
        limit(1, "the ledger shows no record loss to measure against, and fewer than three source types agree")

    if against:
        limit(1, f"some evidence speaks against it ({', '.join(main.evidence_against[:4])})")
    if rival:
        limit(1, f"change {', '.join(rival[:3])} also fits and has not been ruled out")
    if failed:
        limit(1, f"these checks failed: {', '.join(failed)}")
    if poisoned := [i.id for i in items if scan(i.excerpt_masked, i.source)]:
        limit(1, f"evidence it uses contains text that looks like instructions to an AI ({', '.join(poisoned[:4])})")
    final = LEVELS[min(level, cap)]
    trace.append(f"Result: {final}.")
    return {"level": final, "abstain": False, "sources": sources, "unexplained_pct": pct, "rule_trace": trace}
