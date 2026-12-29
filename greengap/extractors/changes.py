"""Fit test for every recent change: right place, right time, right size?

prime_suspect  yes on all three
cleared        location or timing is "no", or the change's own counter is 0
unknown        anything else
"""

import re
from datetime import timedelta

from .common import hunks, mentions, parse_ts, show
from .counts import _line_counts, code_about

TOKEN = re.compile(r"[A-Za-z][\w\-]{2,}")
FIELD_NAME = re.compile(
    (
        r"(?<!\bin )(?<!\bby )(?<!\bfrom )(?<![\w.\-])[\"']?(?![\w\-]+(?:\.[\w\-]+)+:\d{2,5}\b)[\w.\-]+[\"']?\s?(?:="
        r"|:(?=\s?[\"'\d]))"
    )
)  # `carrier` in carrier=X says nothing about X, but host.name:5432 is a name, and so is X in "error in X: 'text'"
COMMENT = re.compile(r"\s*(?:#|--|//|/?\*)")
REVERSIBLE = {
    "commit",
    "code",
    "deploy",
    "schema",
    "config",
    "iam",
    "infra",
}  # an event such as maintenance cannot be undone


def fit_changes(bundle, graph, ledger, errors, fault, window, config, metrics=()):
    """`fault` is {"component", "onset", "onset_end", "last_healthy"}; any of them may be None."""
    texts = {i: _text(bundle, c) for i, c in enumerate(bundle.changes)}
    result = []
    for i, change in enumerate(bundle.changes):
        ts = parse_ts(change.get("ts"))
        if ts and window[1] and ts > window[1]:
            continue
        others = " ".join(t for j, t in texts.items() if j != i).lower()
        places = _places(change, graph, texts[i])
        fit, reasons = {}, {}
        measured = None if places else _measured(texts[i], others, fault["component"], graph, metrics, config)
        if measured:
            places = [measured["component"]]
        resource = None if places else _resource(bundle, change, texts[i], others, fault["component"], graph, config)
        fit["location"], reasons["location"] = _location(places, change, graph, fault["component"], resource)
        fit["timing"], reasons["timing"] = _timing(ts, fault, config["changes"]["max_lag_hours"])
        fit["size"], reasons["size"], explained, logged, proof = _size(
            bundle, texts[i], change.get("diff_path"), others, places, ledger, errors, fault, graph, window, config
        )
        idle = _idle_counter(texts[i], places, ledger, config)
        if fit["location"] == "no" or fit["timing"] == "no":
            verdict = "cleared"
        elif idle:
            verdict, reasons["size"] = "cleared", idle
        else:
            verdict = "prime_suspect" if all(v == "yes" for v in fit.values()) else "unknown"
        why = {
            "cleared": [k for k in ("location", "timing") if fit[k] == "no"] or ["size"],
            "prime_suspect": list(fit),
            "unknown": list(fit),
        }[verdict]
        result.append(
            {
                "id": str(change.get("id") or f"{change['_path']}:{change['_line']}"),
                "ts": ts,
                "type": str(change.get("type") or "unknown"),
                "components": places,
                "summary": str(change.get("summary") or "")[:500],
                "fit": fit,
                "verdict": verdict,
                "reason": "; ".join(reasons[k] for k in why),
                "explained_records": explained,
                "explains_unlogged": explained if not logged else 0,
                "link": _measured_link(measured, fit)
                or _own_metric_link(bundle, change, places, metrics, graph, fit)
                or _setting_link(bundle, change, errors, fault, fit, config)
                or _link(bundle, change, places, ledger, fault, fit, config, resource),
                "text": texts[i],
                "files": change.get("files", []),
                "diff_path": change.get("diff_path"),
                "proof": proof,
                "path": change["_path"],
                "line": change["_line"],
            }
        )
    for c in result:
        if c["link"]:
            c["reason"] += f"; {c['link']}"
    ids = [c["id"] for c in result]
    for c in result:  # two changes with one ID must not share evidence
        if ids.count(c["id"]) > 1:
            c["id"] += f" ({c['path']}:{c['line']})"
    rank = {"prime_suspect": 0, "unknown": 1, "cleared": 2}
    return sorted(
        result,
        key=lambda c: (
            rank[c["verdict"]],
            -sum(v == "yes" for v in c["fit"].values()),
            -(c["ts"].timestamp() if c["ts"] else 0),
        ),
    )


def connected(change):
    """True if an amount or an edited line ties the change to the loss, not only its place and time."""
    return change["fit"]["size"] == "yes" or bool(change["link"])


def suspects(changes):
    """Changes that fit in full. Without one, the only change with a direct link: two of those would be a guess."""
    still_open = [c for c in changes if c["verdict"] != "cleared"]
    prime = [c for c in still_open if c["verdict"] == "prime_suspect"]
    linked = [c for c in still_open if c["fit"]["size"] == "yes"] or [c for c in still_open if c["link"]]
    return prime or (linked if len(linked) == 1 else [])


def _text(bundle, change):
    parts = [str(change.get(k) or "") for k in ("summary", "message", "description", "component")] + change.get(
        "files", []
    )
    return " ".join(parts + change_lines(bundle, change.get("diff_path")))


def _link(bundle, change, places, ledger, fault, fit, config, resource=None):
    """A change of a kind that causes exactly this effect, made at the failing step just before the onset.
    It gives a mechanism but no amount, so size stays unknown and confidence cannot be High."""
    if fit != {"location": "yes", "timing": "yes", "size": "unknown"} or not (fault["component"] in places or resource):
        return None
    if cosmetic(bundle, change.get("diff_path")):
        return None
    hop, shapes = ledger.first, config["changes"]["effects"]
    edited = [line for line in change_lines(bundle, change.get("diff_path")) if not COMMENT.match(line)]
    if hop and hop.unexplained:  # a summary that mentions a join does not show that the join was edited
        effect, text = (
            ("lost", "can remove rows without a log entry")
            if hop.unexplained > 0
            else ("extra", "can write rows more than once")
        )
    elif hop and hop.name == fault["component"] and (kind := _one_kind(hop)):
        effect, shapes = kind, config["changes"]["logged_effects"]
        text = f"can change how many records are {kind.replace('dedup_removed', 'removed as duplicates')}"
    elif not hop and fault["basis"] == "missing run":
        effect, text, edited = (
            "stopped",
            "can stop the runs",
            [*edited, str(change.get("summary") or "")],
        )  # the shape is an action, such as pause
    elif not hop and fault["basis"] == "less input":
        effect, text = "starved", "can remove or hold back the input"
    else:
        return None
    match = next((m for line in edited if (m := re.search(shapes[effect], line, re.I))), None)
    return (
        f'it edits "{match[0].strip()[:40]}" in {resource or fault["component"]}, which {text}; the amount is not proven'
        if match
        else None
    )


def _one_kind(hop):
    """The kind of logged removal that rose, if there is only one."""
    kinds = [k for k, n in hop.anomalous.items() if n]
    return kinds[0] if len(kinds) == 1 else None


def _measured(text, others, component, graph, metrics, config):
    """A metric outside its range, at the fault or above it, whose name holds a field that only this change edits."""
    near = {component, *graph.upstream(component)} if component else set()
    names = {n for n in distinctive(text, config, others) if re.search(r"[-_\d]", n)}
    return next(
        (
            {**m, "component": graph.find(m["component"]), "field": min(shared)}
            for m in metrics
            if m["status"] == "outside"
            and graph.find(m["component"]) in near
            and (shared := names & distinctive(m["metric"], config))
        ),
        None,
    )


def _own_metric_link(bundle, change, places, metrics, graph, fit):
    """A number that this change edited, such as maxReplicas, and the metric of the same name and place that then left
    its range. It is only read from edited lines that hold a number."""
    if fit["location"] != "yes" or fit["timing"] == "no":
        return None
    edited = [x for x in change_lines(bundle, change.get("diff_path")) if re.search(r"\d", x) and not COMMENT.match(x)]
    for m in metrics:
        if m["status"] == "outside" and graph.find(m["component"]) in places:
            for name in re.findall(r"[a-z]{6,}", m["metric"].lower()):
                if name not in ("latency", "records", "seconds", "count") and any(name in x.lower() for x in edited):
                    return (
                        f"it edits a number of {name}, and the metric {m['metric']} of {m['component']} left its usual "
                        f"range; the amount is not proven"
                    )
    return None


def _measured_link(metric, fit):
    if not metric or fit["timing"] == "no":
        return None
    return (
        f"it edits {metric['field']}, and the metric {metric['metric']} of {metric['component']} left its usual range; "
        f"the amount is not proven"
    )


def _setting_link(bundle, change, errors, fault, fit, config):
    """The new error is about a setting that this change edited, such as a memory limit before an out-of-memory kill.
    Runs that finished in between do not clear it: a limit is felt only under load."""
    if fit["location"] != "yes" or fit["timing"] == "no":
        return None
    edited = [line for line in change_lines(bundle, change.get("diff_path")) if not COMMENT.match(line)]
    for e in errors:
        # a line in the log of the failing step can name the bucket or table that refused it
        if not e["new"] or e["component"] != fault["component"] and not mentions(e["path"], fault["component"] or "-"):
            continue
        for name, pair in config["changes"]["settings"].items():
            if re.search(pair["error"], e["sample"], re.I):
                said = [str(change.get("summary") or "")] if pair.get("summary") and not edited else []
                line = next((x for x in [*edited, *said] if re.search(pair["edit"], x, re.I)), None)
                if line:
                    return (
                        f'it edits "{line.strip()[:40]}", and the new error is about {name}; the amount is not proven'
                    )
    return None


TOKENS = re.compile(r"[A-Za-z_]\w*|\d+(?:\.\d+)?|[^\s\w]")
TRAILING = re.compile(r"\s(?:#|//|--)\s.*$")
SETTINGS = (".yaml", ".yml", ".toml", ".ini", ".conf", ".cfg", ".properties", ".json", ".tf", ".env", ".avsc", ".proto")


def cosmetic(bundle, path):
    """True if an edit changes only comments, spaces or the name of a local variable, so that the code still does
    the same. The new name must stand wherever the old one stood, and the edit must hold the line that declares it."""
    file = next((f for f in bundle.files if isinstance(path, str) and f.path == path), None)
    if not file:
        return False
    sides = {"-": [], "+": []}
    for hunk in hunks(file.lines):
        for line in hunk:
            if line[:1] in sides and not COMMENT.match(line[1:]):
                sides[line[0]] += TOKENS.findall(TRAILING.sub("", line[1:]))
    old, new = sides["-"], sides["+"]
    if old == new:
        return True
    pairs = {(a, b) for a, b in zip(old, new) if a != b}
    if len(old) != len(new) or len(pairs) != 1 or any(line.strip().endswith(SETTINGS) for line in file.lines[:4]):
        return False
    a, b = pairs.pop()
    declared = re.search(
        rf"\b(?:let|var|const|val|auto|int|long|double|float|String|final)\s+{re.escape(a)}\s*(?::?=|:)", " ".join(old)
    )
    return bool(
        a.isidentifier() and b.isidentifier() and a not in new and b not in old and old.count(a) > 1 and declared
    )


def change_lines(bundle, path):
    """The lines that a change removed and added, without their signs, if the bundle holds its diff."""
    file = next((f for f in bundle.files if isinstance(path, str) and f.path == path), None)
    return [line[1:] for hunk in hunks(file.lines) for line in hunk if line[:1] in ("+", "-")] if file else []


def _places(change, graph, text):
    """Lineage nodes the change touches: its component, else the files it edits, else its text."""
    if node := graph.find(change.get("component")):
        return [node]
    files = " ".join(change.get("files", []))
    return graph.named_in(files) or graph.named_in(f"{change.get('component') or ''} {change.get('summary') or ''}")


def _resource(bundle, change, text, others, component, graph, config):
    """A name with a hyphen, underscore or digit that only this change uses, such as a bucket or a service account,
    if the logs or the code of the failing step use it too."""
    if not component:
        return None
    names = distinctive(text, config, others) - {n.lower() for n in graph.nodes}
    names = {n for n in names if re.search(r"[-_\d]", n)}
    files = [f for f in bundle.files if f.section == "logs" and mentions(f.path, component)]
    used = set()
    for file in (*files, *code_about(bundle, component)):
        used |= names & distinctive("\n".join(file.lines), config)
    # a masked value such as EMAIL_1 is the same everywhere, but a real name tells the reader more
    return min(used, key=lambda n: (bool(re.fullmatch(r"[a-z]+_\d+", n)), n), default=None)


def _location(places, change, graph, component, resource=None):
    named = change.get("component") or "the changed component"
    if not component:
        return "unknown", "the location of the fault is not known"
    if resource:
        return "yes", f"it touches {resource}, which {component} uses"
    if not places:
        return "unknown", f"{named} is not in the lineage we have"
    above = set(graph.upstream(component))
    hit = next((p for p in places if p == component), None) or next((p for p in places if p in above), None)
    if hit:
        return "yes", f"it touches {hit}, " + (
            "where the fault first shows" if hit == component else f"upstream of {component}"
        )
    return "no", f"it touches {', '.join(places)}, which is not {component} or upstream of it"


def _timing(ts, fault, max_lag):
    onset = fault["onset"]
    if not ts or not onset:
        return "unknown", "the change or the onset has no usable time"
    if ts > (fault["onset_end"] or onset):
        return "no", f"it was made at {show(ts)}, after the onset at {show(onset)}"
    if fault["last_healthy"] and ts < fault["last_healthy"]:
        return (
            "unknown",
            f"it was made at {show(ts)}, but a healthy run started later, at {show(fault['last_healthy'])}",
        )
    lag = onset - ts
    if lag > timedelta(hours=max_lag) and not fault["last_healthy"]:  # else nothing ran between it and the onset
        return (
            "unknown",
            f"it was made {lag.total_seconds() / 3600:.1f} hours before the onset, longer than the {max_lag}-hour limit",
        )
    return "yes", f"it was made {max(lag.total_seconds(), 0) / 60:.0f} minutes before the onset at {show(onset)}"


def distinctive(text, config, exclude=""):
    """Names in the text that are specific enough to link it to a log line."""
    common = set(config["changes"]["common_words"])
    return {
        t.lower()
        for t in TOKEN.findall(text)
        if t.lower() not in common and not re.search(rf"(?<![\w\-]){re.escape(t.lower())}(?![\w\-])", exclude)
    }


def _size(bundle, text, diff_path, others, places, ledger, errors, fault, graph, window, config):
    """(answer, reason, records explained, whether a log category already counts them, proof lines)."""
    hop = ledger.first
    names = distinctive(text, config, others) - {n.lower() for n in graph.nodes}
    if not hop or not hop.abnormal:
        # the step's own name, or a part of it, stands in most of its lines
        names -= {w for n in graph.nodes for w in (*re.split(r"[_\-.]", n.lower()), n.lower().replace("_", "-"))}
        for e in errors:
            shared = sorted(names & distinctive(FIELD_NAME.sub(" ", e["sample"]), config))
            if shared and e["level"] == "ERROR":
                return (
                    "yes",
                    f"no records were lost, but the change and the error share {', '.join(shared[:3])}",
                    0,
                    True,
                    [(e["path"], e["line"])],
                )
        return "unknown", "there is no record loss to compare it with", 0, True, []
    loss, share = hop.abnormal, config["changes"]["size_min_share"]

    if hop.name in places:  # the change edits the very step whose counter is off
        edited = [line for line in change_lines(bundle, diff_path) if not COMMENT.match(line)]
        evidence = "\n".join(edited) if re.search(config["changes"]["text_only"], text, re.I) else text
        for group in (hop.anomalous, hop.not_removed):
            for category, count in group.items():
                if re.search(config["category_words"][category], evidence, re.I):
                    return _judge(
                        count,
                        loss,
                        share,
                        f"it changes the {category} step, which accounts for {count} of {loss} records",
                        True,
                        [(hop.path, n[0]) for n in hop.lines],
                    )

    known = [hop.name, *graph.nodes]
    logged, unlogged, proof_logged, proof_unlogged, shared_words = 0, 0, [], [], set()
    about = {
        kind: [] for kind in hop.anomalous
    }  # category -> (names the change, path, line) for each log line on it without a count
    for file in bundle.files:
        if file.section != "logs":
            continue
        for number, line in enumerate(file.lines, 1):
            shared = names & distinctive(FIELD_NAME.sub(" ", line), config)
            ts = parse_ts(line, window[1])
            if ts and window[0] and not window[0] <= ts <= window[1]:
                continue
            if mentions(line, hop.name) or mentions(file.path, hop.name):
                for kind in about:
                    if re.search(config["category_words"][kind], line, re.I):
                        about[kind].append((shared, file.path, number))
            if not shared:
                continue
            counts = [
                (kind, n)
                for stage, kind, n in _line_counts(line, config, known, file.path)
                if kind in hop.anomalous and (graph.find(stage) or stage) == hop.name
            ]
            if counts:
                logged += sum(n for _, n in counts)
                proof_logged.append((file.path, number))
                shared_words |= shared
            elif re.search(config["loss_words"], line, re.I) and hop.unexplained and mentions(line, hop.name):
                sizes = [int(n.replace(",", "")) for n in re.findall(r"(?<![\w.:\-/])\d[\d,]*(?![\w.:\-/])", line)]
                sizes = [n for n in sizes if 0 < n <= abs(hop.unexplained)]
                if sizes:
                    unlogged += max(sizes)
                    proof_unlogged.append((file.path, number))
                    shared_words |= shared
    if 0 < logged <= loss:
        return _judge(
            logged,
            loss,
            share,
            f"log lines naming {', '.join(sorted(shared_words)[:3])} account for {logged} of {loss} records",
            True,
            proof_logged[:5],
        )
    if 0 < unlogged <= loss:
        return _judge(
            unlogged,
            loss,
            share,
            f"log lines naming {', '.join(sorted(shared_words)[:3])} account for {unlogged} of {loss} records",
            False,
            proof_unlogged[:5],
        )
    for kind, lines in about.items():  # the logs give a reason but no amount: the run records hold the amount
        naming = [x for x in lines if x[0]]
        if naming and len(naming) >= config["changes"]["link_line_share"] * len(lines):
            words = sorted(set().union(*(x[0] for x in naming)))
            return _judge(
                hop.anomalous[kind],
                loss,
                share,
                f"{len(naming)} of {len(lines)} log lines about {kind.replace('_', ' ')} records in {hop.name} "
                f"name {', '.join(words[:3])}, "
                f"and the run records count {hop.anomalous[kind]} of {loss}",
                True,
                [(path, n) for _, path, n in naming[:5]],
            )
    return "unknown", "nothing we have links this change to a number of records", 0, True, []


def _judge(count, loss, share, reason, logged, proof):
    return ("yes" if count >= share * loss else "no"), reason, count, logged, proof


def _idle_counter(text, places, ledger, config):
    """The change edits a filter-like step in a healthy hop, and that step removed nothing."""
    for place in places:
        hop = ledger.hop(place)
        if not hop or hop.divergent:
            continue
        for category, count in hop.logged.items():
            if count == 0 and re.search(config["category_words"][category], text, re.I):
                return f"the {category} step it changes in {place} removed 0 records"
    return None
