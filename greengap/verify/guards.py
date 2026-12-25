"""Checks in code that an answer must pass. The model cannot talk its way past them."""
from ..extractors.common import mentions
from .claims import support


def check(diagnosis, original, removed, cards, triage, unopened):
    """Return [{"guard", "passed", "detail"}]. `original` is the answer before unsupported claims were removed."""
    results = []

    def report(guard, problem, fine):
        results.append({"guard": guard, "passed": problem is None, "detail": problem or fine})

    report("coverage", "you have not read these evidence types: " + "; ".join(f"{k} ({', '.join(ids)})" for k, ids in unopened.items()) if unopened else None,
           "every type of evidence was read")

    lost = [r for r in removed if r["claim"] == "root cause" or r["claim"] in {f"hypothesis {h.id}" for h in original.confirmed}]
    report("grounding", "; ".join(f"{r['claim']} was removed because {r['reason']}" for r in lost) or None, "the conclusion cites real evidence, and its numbers appear there")

    cause, confirmed = original.root_cause, original.confirmed
    problem = None
    if cause and not confirmed:
        problem = "root_cause is set, but no hypothesis is confirmed"
    elif cause and triage["status"] == "false_alarm":
        problem = "the rule-based triage found a false alarm, with evidence. Confirm that hypothesis and set root_cause to null"
    elif confirmed and not cause and triage["status"] == "real_incident":
        problem = "a hypothesis is confirmed, but root_cause is null, and the triage found a real incident: " + "; ".join(s["text"] for s in triage["real_signs"][:2])
    elif not confirmed and triage["status"] == "false_alarm":
        problem = "nothing is confirmed, but the triage found evidence of a false alarm: " + "; ".join(s["text"] for s in triage["false_alarm_signs"][:2])
    report("consistency", problem, "the verdict, the hypotheses and the root cause agree")

    if not cause:
        suspects = _ignored_suspects(diagnosis, cards)
        report("suspect", suspects, "no prime suspect was ignored")
        return results

    ids = support(original)
    changes = {c["id"]: c for c in cards.changes}
    change, problem = changes.get(cause.change_id) if cause.change_id else None, None
    if cause.change_id and not change:
        problem = f"there is no change {cause.change_id!r}. Known changes: {', '.join(list(changes)[:10]) or 'none'}"
    elif change and change["verdict"] == "cleared":
        problem = f"change {change['id']} was cleared: {change['reason']}"
    elif change and cards.ids["change", change["id"]] not in ids:
        problem = f"the root cause names change {change['id']} but does not cite its evidence, {cards.ids['change', change['id']]}"
    elif not change:
        cited = [c for c in cards.changes if cards.ids["change", c["id"]] in ids]
        if cited and all(c["verdict"] == "cleared" for c in cited):
            problem = f"the only change it cites was cleared: {cited[0]['reason']}"
    report("change", problem, "the change it names is real and was not cleared" if change else "it does not rest on a cleared change")

    graph, first = cards.graph, cards.fault["component"]
    node = graph.find(cause.component)
    problem = None
    if not node and not any(mentions(e.excerpt_masked, cause.component) for e in map(cards.store.get, ids) if e):
        problem = f"{cause.component!r} is not a known component, and the cited evidence does not mention it"
    elif cards.ledger.first and first and node != first and node not in graph.upstream(first):
        if node:
            problem = f"{node} is not at or upstream of {first}, where the records first go missing"
        elif not change or change["fit"]["location"] == "no":
            problem = f"{cause.component!r} is not in the lineage, so nothing shows that it is upstream of {first}, where the records first go missing"
    report("upstream", problem, "the root cause is at or upstream of the place where the fault first shows" if node and cards.ledger.first else "the position of the component could not be checked against the ledger")
    report("suspect", _ignored_suspects(diagnosis, cards), "no prime suspect was ignored")
    return results


def _ignored_suspects(diagnosis, cards):
    """A change that fits on place, time and size needs an answer, even if that answer is a rejection."""
    used = {i for h in diagnosis.hypotheses for i in (*h.evidence_for, *h.evidence_against)}
    if diagnosis.root_cause:
        used |= set(diagnosis.root_cause.evidence)
    ignored = [c for c in cards.changes if c["verdict"] == "prime_suspect" and cards.ids["change", c["id"]] not in used]
    if ignored:
        return "; ".join(f"change {c['id']} ({cards.ids['change', c['id']]}) fits on location, timing and size, but no hypothesis deals with it" for c in ignored[:3])
