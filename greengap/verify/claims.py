"""Removes claims that cite missing evidence or state numbers that the cited evidence does not contain."""

import re

NOT_NUMBERS = re.compile(
    r"EV-[A-Z]+-\d+|<[A-Z]+_\d+>|[\w./\-]+\.[A-Za-z]\w*:\d+(?:-\d+)?"
)  # evidence IDs, masks, file:line
DATE = re.compile(r"\b(\d{4})[-/](\d\d)[-/](\d\d)(?=\b|T)")
CLOCK = re.compile(r"(?<![\d:])(\d{1,2}):(\d\d)(?::(\d\d)(?:[.,]\d+)?)?(?![\d:])")
NUMBER = re.compile(
    r"(?<![A-Za-z0-9_.])(?<![A-Za-z_]-)(\d{1,3}(?:,\d{3})+(?!\d)|\d+)(\.\d+)?(k|K|M|B)?(?![A-Za-z0-9_]*[0-9_])"
)
SCALE = {"k": 1e3, "K": 1e3, "M": 1e6, "B": 1e9}
WORDS = re.compile(r"(?i)\b(hundreds?|thousands?|millions?|billions?|dozens?|half|twice|double|triple)\b")


def facts(text):
    """Every date, time and number in a text, in one comparable form."""
    text = NOT_NUMBERS.sub(" ", text)
    found = {f"{m[1]}-{m[2]}-{m[3]}" for m in DATE.finditer(text)}
    text = DATE.sub(lambda m: " ", text)
    text = re.sub(r"(?<![A-Za-z])T(?=\d\d:)", " ", text)
    for m in CLOCK.finditer(text):
        found.add(f"{int(m[1]):02d}:{m[2]}" + (f":{m[3]}" if m[3] and m[3] != "00" else ""))
    text = CLOCK.sub(" ", text)
    for m in NUMBER.finditer(text):
        found.add(float(m[1].replace(",", "") + (m[2] or "")) * SCALE.get(m[3], 1))
    return found | {w.lower().rstrip("s") for w in WORDS.findall(text)}


def ungrounded(text, items):
    """Numbers in `text` that none of the evidence items contains."""
    known = set()
    for item in items:
        known |= facts(item.excerpt_masked)
    known |= {k[:5] for k in known if isinstance(k, str) and re.fullmatch(r"\d\d:\d\d:\d\d", k)}
    return sorted(map(_show, facts(text) - known))


def _show(value):
    return (
        f"{value:g}"
        if isinstance(value, float) and value < 1e6
        else str(int(value))
        if isinstance(value, float)
        else value
    )


def check(diagnosis, store):
    """Return (a copy with only supported claims, list of what was removed and why)."""
    result, removed = diagnosis.model_copy(deep=True), []

    def supported(label, text, ids, more=()):
        """The IDs that exist, or None if the claim cannot stand."""
        real = list(dict.fromkeys(i for i in ids if store.get(i)))
        items = [store.get(i) for i in [*real, *more] if store.get(i)]
        if not items:
            problem = f"it cites {', '.join(ids[:5])}, which does not exist" if ids else "it cites no evidence"
        elif missing := ungrounded(text, items):
            problem = f"{', '.join(missing[:5])} is not in the evidence it cites"
        else:
            return real
        removed.append({"claim": label, "text": text[:300], "reason": problem})
        return None

    for h in result.hypotheses:
        against = list(dict.fromkeys(i for i in h.evidence_against if store.get(i)))
        ids = supported(f"hypothesis {h.id}", h.statement, h.evidence_for, against if h.status != "confirmed" else ())
        h.evidence_against = against
        h.evidence_for = ids or [i for i in h.evidence_for if store.get(i)]
        if ids is None:
            h.status = "unsupported"
    kept = [h for h in result.hypotheses if h.status != "unsupported"]
    lost = [h for h in result.hypotheses if h.status == "unsupported"]
    for h in lost:  # keep the idea visible, but never as a result
        h.status, h.statement = (
            "open",
            h.statement
            if not ungrounded(h.statement, [store.get(i) for i in (*h.evidence_for, *h.evidence_against)])
            else "(removed: it stated numbers that its evidence does not contain)",
        )
    result.hypotheses = kept + lost

    if cause := result.root_cause:
        ids = supported("root cause", f"{cause.component}. {cause.mechanism}", cause.evidence, support(result))
        result.root_cause = None if ids is None else cause.model_copy(update={"evidence": ids})
    result.causal_chain = [
        link.model_copy(update={"evidence": ids})
        for link in result.causal_chain
        if (ids := supported("causal chain", f"{link.from_} -> {link.to}", link.evidence))
    ]
    result.timeline = [
        e.model_copy(update={"evidence": ids})
        for e in result.timeline
        if (ids := supported("timeline", f"{e.ts} {e.event}", e.evidence))
    ]
    result.symptoms = [
        s.model_copy(update={"evidence": ids})
        for s in result.symptoms
        if (ids := supported("symptom", s.text, s.evidence))
    ]
    return result, removed


def main_hypothesis(diagnosis):
    """The confirmed hypothesis that states the root cause."""
    confirmed, cause = diagnosis.confirmed, diagnosis.root_cause
    if cause:
        for h in confirmed:
            if set(h.evidence_for) & set(cause.evidence):
                return h
    return confirmed[0] if confirmed else None


def support(diagnosis):
    """Evidence IDs behind the conclusion."""
    main = main_hypothesis(diagnosis)
    cause = diagnosis.root_cause
    return list(dict.fromkeys([*(cause.evidence if cause else []), *(main.evidence_for if main else [])]))
