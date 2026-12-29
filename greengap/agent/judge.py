"""Asks the model one narrow question that rules answer badly: what does this edit do to the records?

It runs only when the rules leave a real incident open. Code picks the changes to ask about, compares the predicted
effect with the measured one, and asks again with the edit turned round: a model that expects the same damage from both
directions did not read the edit. An answer counts only if exactly one change fits."""

import json

from ..extractors.changes import COMMENT, change_lines, cosmetic, suspects
from ..extractors.common import hunks, mentions
from ..security.injection import scan

EFFECTS = ("fewer records", "extra records", "rejected records", "job fails", "job is slow", "wrong values", "nothing")
SCHEMA = {
    "type": "object",
    "properties": {
        "old": {"type": "string"},
        "new": {"type": "string"},
        "follows": {"type": "string", "enum": list(EFFECTS)},
        "match": {"type": "boolean"},
    },
    "required": ["old", "new", "follows", "match"],
}
MARKS = {"-": "REMOVED: ", "+": "ADDED:   "}


def measured(cards):
    """(what was seen in words, the predicted effects that agree with it), or None."""
    first = cards.ledger.first
    if first:
        if first.status == "zero_output_job_failed":
            return f"{first.name} fails and writes nothing", {"job fails"}
        if (first.unexplained or 0) < 0 or first.not_removed:
            return f"{first.abnormal} extra records come out of {first.name}", {"extra records"}
        fits = {"fewer records", "job is slow"} if first.kind == "transfer" else {"fewer records"}
        if {"rejected", "late"} & {k for k, n in first.anomalous.items() if n}:
            return f"{first.name} rejects or drops {first.abnormal} of {first.n_in} records", {
                "fewer records",
                "rejected records",
            }
        return f"{first.abnormal} of {first.n_in} records go missing at {first.name}", fits
    errors = [e for e in cards.errors if e["new"] and e["level"] == "ERROR"]
    if errors:
        return f"new error: {errors[0]['sample'][:200]}", {"job fails", "rejected records"}
    volume = next((h for h in cards.ledger.hops if h.volume.get("unusual")), None)
    if volume:
        less = volume.volume["median_in"] < volume.volume["baseline_median_in"]
        return f"{volume.name} receives {'fewer' if less else 'more'} records than usual", {
            "fewer records" if less else "extra records"
        }
    return None


def candidates(cards, limit):
    """Open changes at the right place and time that hold a real edit without planted instructions."""
    found = []
    for change in cards.changes:
        lines = [x for x in change_lines(cards.bundle, edit_of(change, cards)) if x.strip() and not COMMENT.match(x)]
        if (
            change["verdict"] != "cleared"
            and change["fit"]["location"] == change["fit"]["timing"] == "yes"
            and lines
            and not cosmetic(cards.bundle, edit_of(change, cards))
            and not scan(change["text"], change["path"])
        ):
            found.append(change)
    return found[:limit]


def edit_of(change, cards):
    """The path of the diff. A release without one carries the edit of the only commit with a diff that it names."""
    if change["diff_path"]:
        return change["diff_path"]
    named = [c["diff_path"] for c in cards.changes if c["diff_path"] and mentions(change["summary"], c["id"])]
    return named[0] if len(named) == 1 else None


def shown(bundle, path, backwards=False):
    """The diff with its marks as words, because a small model overlooks + and -."""
    file = next(f for f in bundle.files if f.path == path)
    marks = dict(zip(MARKS, reversed(MARKS.values()))) if backwards else MARKS
    return "\n".join(marks.get(line[:1], " " * 9) + line[1:] for hunk in hunks(file.lines) for line in hunk)[:2600]


def judge(ask, cards, config):
    """`ask` takes a dict for the prompt and returns the reply text. Returns (change ID or None, a note)."""
    if suspects(cards.changes) or cards.outside:
        return None, "the rules settled it without the model"
    seen, asked = measured(cards), candidates(cards, config["agent"]["max_judged_changes"])
    if not seen or not asked:
        return None, "no open change with a recorded edit was left for the model to judge"
    known = {
        "effect": seen[0],
        "where": cards.fault["component"] or "not known",
        "errors": "; ".join(e["sample"][:220] for e in cards.errors[:5] if e["new"]) or "none",
        "metrics": "; ".join(
            f"{m['component']} {m['metric']} reached {m['peak']}, usual {m['baseline']['low']} to "
            f"{m['baseline']['high']}"
            for m in cards.metrics
            if m["status"] == "outside"
        )[:800]
        or "none",
    }

    def damage(change, summary, backwards=False):
        """The model's answer if it expects the measured effect, or None."""
        text = ask(
            {
                **known,
                "component": ", ".join(change["components"]) or "an unnamed component",
                "change": f"{change['type']}: {summary}",
                "diff": shown(cards.bundle, edit_of(change, cards), backwards),
            }
        )
        try:
            answer = json.loads(text)
            return answer if answer["match"] is True and answer["follows"] in seen[1] else None
        except (ValueError, KeyError, TypeError, RecursionError):
            return None

    fitting = []
    for change in asked:
        answer = damage(change, change["summary"][:300])
        # the summary would give the real direction away
        if answer and not damage(change, "an edit without a description", backwards=True):
            fitting.append((change, answer))
    if len(fitting) != 1:
        return None, f"the model judged {len(asked)} open change(s), and {len(fitting) or 'none'} fit the fault"
    change, answer = fitting[0]
    change["judged"] = True
    change["link"] = (
        f'the model read the edit as "{str(answer["new"])[:200]}" and expects {answer["follows"]}, which was measured; '
        f"the amount is not proven"
    )
    change["reason"] += f"; {change['link']}"
    return change["id"], f"the model connected change {change['id']} to the fault, and the rules checked the rest"
