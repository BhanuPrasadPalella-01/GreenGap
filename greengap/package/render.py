"""Draws report.html from a package. The page has no JavaScript, and every value in it is escaped."""

import json
import re
import shlex
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .. import decisions

HERE = Path(__file__).parent
# characters that are invisible or that reorder text could make a page show something other than the data
HIDDEN = re.compile(
    "[\x00-\x08\x0b-\x1f\x7f-\x9f\u00ad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]"
)
LABELS = {"APPROVE": "Approve", "REJECT": "Reject", "REQUEST_MORE_INVESTIGATION": "Investigate more"}
VERDICT_ORDER = {"prime_suspect": 0, "unknown": 1, "cleared": 2}


def visible(value):
    if isinstance(value, str) and HIDDEN.search(value):
        return HIDDEN.sub(lambda m: f"[U+{ord(m[0]):04X}]", str(value))
    return value


ENV = Environment(
    loader=FileSystemLoader(HERE),
    autoescape=True,
    undefined=StrictUndefined,
    finalize=visible,
    trim_blocks=True,
    lstrip_blocks=True,
)
ENV.filters["words"] = lambda text: str(text).replace("_", " ")
ENV.filters["count"] = lambda n: f"{n:,}" if isinstance(n, (int, float)) else "unknown"


def write_report(out, folder):
    (Path(folder) / "report.html").write_text(render(out, folder), encoding="utf-8")


def render(out, folder, token=None, following=None):
    """`token` and `following` are set only by the server. Without a token, the page shows commands in place of a
    form.
    """
    folder = Path(folder)
    package, seal = json.loads((folder / "package.json").read_text(encoding="utf-8")), decisions.fingerprint(folder)
    # packages from before these fields existed must still open
    package["diagnosis"].setdefault("other_faults", [])
    package.setdefault("files_checked", [])
    package["remediation"]["stop_the_leak"].setdefault("tried_on_copy", [])
    decision = decisions.load(out, package["incident_id"])
    command = [
        "greengap",
        "decide",
        package["incident_id"],
        "{}",
        "--by",
        "YOUR NAME",
        "--package",
        seal[:12],
        *(["--out", str(out)] if str(out) != "out" else []),
    ]
    cause = (package["diagnosis"]["root_cause"] or {}).get("change_id")
    return ENV.get_template("report.html.j2").render(
        p=package,
        seal=seal,
        token=token,
        following=following,
        decision=decision,
        current=bool(decision and decision.get("package_sha256") == seal),
        labels=LABELS,
        commands={o: shlex.join([o if part == "{}" else part for part in command]) for o in LABELS},
        waterfall=waterfall(package["ledger"]),
        hops=nearby(package["ledger"]),
        cause=cause,
        changes=sorted(package["changes"], key=lambda c: (c["id"] != cause, VERDICT_ORDER[c["verdict"]])),
        steps=trace_steps(folder / "trace.jsonl"),
    )


def shown_hop(ledger):
    """The first step that lost records, or else the step that removed the most."""
    counted = [h for h in ledger["hops"] if h["n_in"] is not None and h["n_out"] is not None]
    return next((h for h in counted if h["name"] == ledger["first_divergent_hop"]), None) or max(
        counted, key=lambda h: sum(h["logged"].values()), default=None
    )


def waterfall(ledger):
    """Rows of the chart: start and width in percent of the largest number."""
    hop = shown_hop(ledger)
    if not hop:
        return None
    top, level = max(hop["n_in"], hop["n_out"], 1), hop["n_in"]
    rows = [
        {"label": "In", "value": hop["n_in"], "start": 0, "width": 100 * hop["n_in"] / top, "kind": "total", "note": ""}
    ]
    for name, count in hop["logged"].items():
        odd = hop["anomalous"].get(name, 0)
        if count:
            kept = max(level - count, 0)
            rows.append(
                {
                    "label": name,
                    "value": -count,
                    "start": 100 * kept / top,
                    "width": 100 * min(count, level) / top,
                    "kind": "bad" if odd else "normal",
                    "note": "normal" if not odd else "abnormal" if odd >= count else f"{odd:,} abnormal",
                }
            )
            level = kept
    lost = hop["unexplained"] or 0
    rows.append(
        {
            "label": "unexplained",
            "value": -lost,
            "start": 100 * min(hop["n_out"], level) / top,
            "width": 100 * min(abs(lost), top) / top,
            "kind": "bad",
            "note": ("no log entry" if lost > 0 else "surplus" if lost < 0 else ""),
        }
    )
    rows.append(
        {
            "label": "Out",
            "value": hop["n_out"],
            "start": 0,
            "width": 100 * hop["n_out"] / top,
            "kind": "total",
            "note": "",
        }
    )
    return {"name": hop["name"], "rows": rows, "runs": hop["runs_abnormal"] or hop["runs_checked"]}


def nearby(ledger, limit=5):
    """The steps around the first bad one, in pipeline order."""
    hops = [h for h in ledger["hops"] if h["kind"] == "job" or h["name"] == ledger["first_divergent_hop"]]
    at = next((i for i, h in enumerate(hops) if h["name"] == ledger["first_divergent_hop"]), 0)
    start = max(min(at - 1, len(hops) - limit), 0)
    return {"shown": hops[start : start + limit], "hidden": max(len(hops) - limit, 0)}


def trace_steps(path, limit=400):
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    steps = []
    for line in lines[:limit]:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        details = {k: v for k, v in event.items() if k not in ("step", "ts", "event", "new_messages", "result")}
        text = json.dumps(details, ensure_ascii=False)
        steps.append(
            {
                "step": event.get("step"),
                "event": event.get("event"),
                "text": text[:400] + (" [cut]" if len(text) > 400 else ""),
            }
        )
    return steps
