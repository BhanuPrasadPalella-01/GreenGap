"""Diagnosis without a model. It proposes a cause only when a change fits, and otherwise leaves it open."""

from textwrap import shorten

from ..extractors.changes import distinctive, suspects as find_suspects
from ..extractors.common import show
from .diagnosis import Diagnosis


def diagnose(cards, triage, config):
    if triage["status"] == "false_alarm":
        signs = triage["false_alarm_signs"]
        ids = list(dict.fromkeys(i for s in signs for i in s["evidence"]))[:30]
        return _build(
            [
                {
                    "id": "H1",
                    "statement": "This is a false alarm: "
                    + "; ".join(shorten(s["text"], 250, placeholder="") for s in signs[:4]),
                    "status": "confirmed",
                    "evidence_for": ids,
                }
            ],
            timeline=_timeline(cards, []),
        )

    first, component = cards.ledger.first, cards.fault["component"]
    effect, effect_ids = _effect(cards, first)
    open_changes = [c for c in cards.changes if c["verdict"] != "cleared"]
    suspects = sorted(find_suspects(cards.changes), key=lambda c: -c["explained_records"])
    hypotheses, explained, confirmed = [], 0, []
    for c in [*suspects, *(c for c in open_changes if c not in suspects)][:6]:
        ids = [cards.ids["change", c["id"]], *c.get("proof_ids", [])]
        explained += c["explained_records"]
        fits = (
            c in suspects
            and effect
            and (not confirmed or (first and c["explained_records"] and explained <= cards.ledger.abnormal_total))
        )
        if fits:
            confirmed.append(c)
        hypotheses.append(
            {
                "id": f"H{len(hypotheses) + 1}",
                "status": "confirmed" if fits else "open",
                "evidence_for": [*ids, *effect_ids] if fits else ids,
                "statement": f"Change {c['id']} caused the incident: {_short(c['summary'])}"
                + (f". Effect: {effect}" if fits else ""),
            }
        )
    for c in [c for c in cards.changes if c["verdict"] == "cleared"][:5]:
        hypotheses.append(
            {
                "id": f"H{len(hypotheses) + 1}",
                "status": "rejected",
                "evidence_for": [],
                "evidence_against": [cards.ids["change", c["id"]]],
                "statement": f"Change {c['id']} caused the incident: {_short(c['summary'])}",
            }
        )
    if cards.outside and not confirmed:
        ids, text = list(dict.fromkeys([*cards.outside["ids"], *effect_ids])), cards.outside["text"]
        hypotheses.append(
            {"id": f"H{len(hypotheses) + 1}", "status": "confirmed", "evidence_for": ids, "statement": text}
        )
        return _build(
            hypotheses,
            {"component": cards.outside["component"], "change_id": None, "mechanism": text, "evidence": ids},
            [
                {
                    "from": {
                        "service": "the failing service",
                        "source": "the source",
                        "left behind": "the earlier run",
                    }.get(cards.outside["kind"], text[:60]),
                    "to": effect,
                    "evidence": ids,
                }
            ],
            _timeline(cards, []),
            _symptoms(triage),
        )
    if not confirmed and effect:
        hypotheses.append(
            {
                "id": f"H{len(hypotheses) + 1}",
                "status": "open",
                "evidence_for": effect_ids,
                "statement": f"The cause is unknown. What is known: {effect}",
            }
        )
    if not hypotheses:
        signal = [cards.ids[k] for k in cards.ids if k[0] == "signal"]
        hypotheses.append(
            {"id": "H1", "status": "open", "evidence_for": signal, "statement": "The data does not show what happened"}
        )
    if not confirmed:
        return _build(hypotheses, timeline=_timeline(cards, open_changes), symptoms=_symptoms(triage))

    c = confirmed[0]
    ids = hypotheses[0]["evidence_for"]
    upstream = [
        n
        for n in c["components"]
        if component and (cards.graph.find(n) == component or cards.graph.find(n) in cards.graph.upstream(component))
    ]
    named = (
        sorted(
            set().union(*(distinctive(e["sample"], config) for e in cards.errors if e["new"]))
            & distinctive(c["summary"], config)
        )
        if not first
        else []
    )
    where = next(iter(upstream or c["components"]), None) or component or next(iter(named), "unknown component")
    chain = [{"from": f"change {c['id']}: {_short(c['summary'])}", "to": effect, "evidence": ids}]
    below = cards.graph.downstream(component) if component else []
    if below and ("lineage", 0) in cards.ids:
        chain.append(
            {"from": component, "to": f"downstream: {', '.join(below[:5])}", "evidence": [cards.ids["lineage", 0]]}
        )
    return _build(
        hypotheses,
        {
            "component": where,
            "change_id": c["id"],
            "mechanism": f"{_short(c['summary'])}. Effect: {effect}",
            "evidence": ids,
        },
        chain,
        _timeline(cards, open_changes),
        _symptoms(triage),
    )


def _short(text):
    return shorten(text, 300, placeholder="") or "no description"


def _effect(cards, first):
    if first:
        text = (
            f"{first.name} failed with no output"
            if first.status == "zero_output_job_failed"
            else f"{first.abnormal} of {first.n_in} records missing or in excess at {first.name}"
        )
        return text, [cards.ids["ledger", first.name]]
    found = [(i, e) for i, e in enumerate(cards.errors) if e["level"] == "ERROR" and e["new"]]
    if found:
        i, e = found[0]
        return (
            f"new error in {e['component'] or 'an unnamed component'}: {shorten(e['sample'], 200, placeholder='')}",
            [cards.ids["error", i]],
        )
    stopped = next(
        (
            (i, x)
            for i, x in enumerate(cards.freshness["runs"])
            if x["problem"] == "missing_run" and x["job"] == cards.fault["component"]
        ),
        None,
    )
    if stopped:
        return f"{stopped[1]['job']} stopped running: {stopped[1]['detail']}", [cards.ids["run", stopped[0]]]
    hop = next((h for h in cards.ledger.hops if h.volume.get("unusual")), None)
    if hop:
        return f"unusual input volume at {hop.name}", [cards.ids["ledger", hop.name]]
    return "", []


def _symptoms(triage):
    return [
        {"text": shorten(s["text"], 400, placeholder=""), "evidence": s["evidence"]} for s in triage["real_signs"][:10]
    ]


def _timeline(cards, changes):
    events = [
        (c["ts"], f"change {c['id']}: {_short(c['summary'])}", cards.ids["change", c["id"]]) for c in changes if c["ts"]
    ]
    if cards.ledger.first and cards.ledger.first.onset:
        events.append(
            (
                cards.ledger.first.onset,
                f"first abnormal run at {cards.ledger.first.name}",
                cards.ids["ledger", cards.ledger.first.name],
            )
        )
    events += [
        (e["first"], f"first new error in {e['component'] or 'an unnamed component'}", cards.ids["error", i])
        for i, e in enumerate(cards.errors[:5])
        if e["new"] and e["first"]
    ]
    if cards.signal_ts and ("signal", 0) in cards.ids:
        events.append((cards.signal_ts, "signal raised", cards.ids["signal", 0]))
    return [{"ts": show(ts), "event": text, "evidence": [i]} for ts, text, i in sorted(events, key=lambda e: e[0])][:25]


LIMITS = {"statement": 1500, "mechanism": 1500, "event": 1500, "text": 1500, "from": 500, "to": 500, "component": 200}


def _fit(value, key=None):
    """Cut text to what Diagnosis accepts. Names and summaries come from the incident and can have any length."""
    if isinstance(value, dict):
        return {k: _fit(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_fit(v) for v in value]
    return value[: LIMITS[key]] if isinstance(value, str) and key in LIMITS else value


def _build(hypotheses, cause=None, chain=(), timeline=(), symptoms=()):
    return Diagnosis.model_validate(
        _fit(
            {
                "hypotheses": hypotheses,
                "root_cause": cause,
                "causal_chain": list(chain),
                "timeline": list(timeline),
                "symptoms": list(symptoms),
            }
        )
    )
