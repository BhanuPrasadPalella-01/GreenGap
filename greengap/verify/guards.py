"""Checks in code that an answer must pass. The model cannot talk its way past them."""

from ..extractors.changes import connected, suspects
from ..extractors.common import mentions, words
from .claims import support
from .confidence import source_type


EFFECT = {"LEDGER", "RUN", "METRIC", "SIGNAL", "ALERT", "SLA", "LINEAGE", "PAST"}


def check(diagnosis, original, removed, cards, triage, unopened):
    """Return [{"guard", "passed", "detail"}]. `original` is the answer before unsupported claims were removed."""
    results = []

    def report(guard, problem, fine):
        results.append({"guard": guard, "passed": problem is None, "detail": problem or fine})

    report(
        "coverage",
        "you have not read these evidence types: " + "; ".join(f"{k} ({', '.join(ids)})" for k, ids in unopened.items())
        if unopened
        else None,
        "every type of evidence was read",
    )

    lost = [
        r
        for r in removed
        if r["claim"] == "root cause" or r["claim"] in {f"hypothesis {h.id}" for h in original.confirmed}
    ]
    kinds = {i.kind for i in map(cards.store.get, support(original)) if i}
    restated = original.root_cause and not original.root_cause.change_id and kinds and kinds <= EFFECT
    unsupported = (
        original.root_cause
        and not lost
        and not any(source_type(i, cards.bundle) for i in map(cards.store.get, support(diagnosis)) if i)
    )
    report(
        "grounding",
        (
            "the root cause rests only on the alert, the SLA or the lineage. These describe the effect and prove "
            "no cause. Cite other evidence, or set root_cause to null"
        )
        if unsupported
        else (
            "the root cause names no change and cites only counts, which show the effect and not its cause. Cite what "
            "caused it, or set root_cause to null"
        )
        if restated
        else "; ".join(f"{r['claim']} was removed because {r['reason']}" for r in lost) or None,
        "the conclusion cites real evidence, and its numbers appear there",
    )

    cause, confirmed = original.root_cause, original.confirmed
    problem = None
    if cause and not confirmed:
        problem = "root_cause is set, but no hypothesis is confirmed"
    elif cause and triage["status"] == "false_alarm":
        problem = (
            "the rule-based triage found a false alarm, with evidence. Confirm that hypothesis and set root_cause "
            "to null"
        )
    elif confirmed and not cause and triage["status"] == "real_incident":
        problem = (
            "a hypothesis is confirmed, but root_cause is null, and the triage found a real incident: "
            + "; ".join(s["text"] for s in triage["real_signs"][:2])
        )
    elif not confirmed and triage["status"] == "false_alarm":
        problem = "nothing is confirmed, but the triage found evidence of a false alarm: " + "; ".join(
            s["text"] for s in triage["false_alarm_signs"][:2]
        )
    report("consistency", problem, "the verdict, the hypotheses and the root cause agree")

    if not cause:
        report(
            "suspect", _ignored_suspects(diagnosis, cards, triage), "no strong suspect was ignored or left undecided"
        )
        return results

    ids = support(original)
    changes = {c["id"]: c for c in cards.changes}
    change, problem = changes.get(cause.change_id) if cause.change_id else None, None
    if cause.change_id and not change:
        problem = f"there is no change {cause.change_id!r}. Known changes: {', '.join(list(changes)[:10]) or 'none'}"
    elif change and change["verdict"] == "cleared":
        problem = f"change {change['id']} was cleared: {change['reason']}"
    elif change and not connected(change):
        problem = (
            f"nothing connects change {change['id']} to the effect except its place or time. Name a change that a "
            f"count, a log line or an edited line connects to it, or set change_id to null and do not cite this one"
        )
    elif change and cards.ids["change", change["id"]] not in ids:
        problem = (
            f"the root cause names change {change['id']} but does not cite its evidence, "
            f"{cards.ids['change', change['id']]}"
        )
    elif not change:
        cited = [c for c in cards.changes if cards.ids["change", c["id"]] in ids]
        if cited and all(c["verdict"] == "cleared" for c in cited):
            problem = f"the only change it cites was cleared: {cited[0]['reason']}"
        elif cited and not any(connected(c) for c in cited):
            problem = f"it cites change {cited[0]['id']}, but nothing connects that change to the effect. Leave it out"
    report(
        "change",
        problem,
        "the change it names is real, was not cleared and is connected to the effect"
        if change
        else "it does not rest on a change that was cleared or that nothing connects to the effect",
    )

    graph, first = cards.graph, cards.fault["component"]
    node = graph.find(cause.component)
    problem = None
    if not node and not any(mentions(e.excerpt_masked, cause.component) for e in map(cards.store.get, ids) if e):
        problem = f"{cause.component!r} is not a known component, and the cited evidence does not mention it"
    elif (
        change and change["components"] and _key(cause.component) not in map(_key, [*change["components"], first or ""])
    ):
        problem = (
            f"change {change['id']} touches {', '.join(change['components'][:3])}, not {cause.component!r}. Name "
            f"the step where the change went wrong"
        )
    elif cards.ledger.first and first and node != first and node not in graph.upstream(first):
        if node:
            problem = f"{node} is not at or upstream of {first}, where the records first go missing"
        elif not change or change["fit"]["location"] == "no":
            problem = (
                f"{cause.component!r} is not in the lineage, so nothing shows that it is upstream of {first}, where "
                f"the records first go missing"
            )
    report(
        "upstream",
        problem,
        "the root cause is at or upstream of the place where the fault first shows"
        if node and cards.ledger.first
        else "the position of the component could not be checked against the ledger",
    )
    report("suspect", _ignored_suspects(diagnosis, cards, triage), "no strong suspect was ignored or left undecided")
    return results


def _key(name):
    return "".join(words(name))


def _ignored_suspects(diagnosis, cards, triage):
    """A change that fits on place, time and size needs an answer, even if that answer is a rejection."""
    used = {i for h in diagnosis.hypotheses for i in (*h.evidence_for, *h.evidence_against)}
    if diagnosis.root_cause:
        used |= set(diagnosis.root_cause.evidence)
    ignored = [c for c in cards.changes if c["verdict"] == "prime_suspect" and cards.ids["change", c["id"]] not in used]
    if ignored:
        return "; ".join(
            (
                f"change {c['id']} ({cards.ids['change', c['id']]}) fits on location, timing and size, but no "
                f"hypothesis deals with it"
            )
            for c in ignored[:3]
        )
    if diagnosis.root_cause or triage["status"] == "false_alarm":
        return None
    rejected = {
        i for h in diagnosis.hypotheses if h.status == "rejected" for i in (*h.evidence_for, *h.evidence_against)
    }
    undecided = [c for c in suspects(cards.changes) if cards.ids["change", c["id"]] not in rejected]
    if undecided:
        return "; ".join(
            (
                f"change {c['id']} ({cards.ids['change', c['id']]}) is the strongest suspect, but it was left open. "
                f"Confirm it as the root cause, or reject it and cite what speaks against it"
            )
            for c in undecided[:3]
        )
    if cards.outside and not set(cards.outside["ids"]) & rejected:
        return (
            f"this points to a cause at {cards.outside['component']} ({', '.join(cards.outside['ids'])}): "
            f"{cards.outside['text']}. Confirm it as the root cause without a change, or reject it and cite what "
            f"speaks against it"
        )
