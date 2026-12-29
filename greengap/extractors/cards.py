"""Runs every extractor and stores each finding as evidence with an ID."""

from dataclasses import dataclass, field, replace

from ..config import settings
from ..evidence.store import EvidenceStore
from . import alerts, changes, errors, freshness, metrics, outside, past
from .common import hunks, parse_ts, show, plain
from .counts import read_runs, resolve_window
from .ledger import build_ledger
from .lineage import build_graph


@dataclass
class Cards:
    bundle: object
    store: EvidenceStore
    window: tuple
    signal_ts: object
    runs: list
    graph: object
    ledger: object
    errors: list = field(default_factory=list)
    alerts: list = field(default_factory=list)
    metrics: list = field(default_factory=list)
    freshness: dict = field(default_factory=dict)
    fault: dict = field(default_factory=dict)
    changes: list = field(default_factory=list)
    past: list = field(default_factory=list)
    one_source: dict | None = None
    others: list = field(default_factory=list)  # further faults with a cause of their own
    outside: dict | None = None  # a cause that no change of ours explains
    ids: dict = field(default_factory=dict)  # (card, key) -> evidence ID


def build_cards(bundle, config=None):
    config = config or settings()
    window = resolve_window(bundle)
    runs = read_runs(bundle, config, window)
    graph = build_graph(bundle, runs)
    ledger = build_ledger(bundle, runs, graph, window, config)
    signal_ts = parse_ts(bundle.signal.get("ts")) or parse_ts(bundle.signal.get("message"))
    cards = Cards(bundle, EvidenceStore(bundle.masker), window, signal_ts, runs, graph, ledger)
    cards.errors = errors.cluster_errors(bundle, graph, window)
    cards.alerts = alerts.group_alerts(bundle, graph, config)
    cards.metrics = metrics.check_metrics(bundle, window, config)
    cards.freshness = freshness.check_freshness(bundle, runs, ledger, window, signal_ts, config)
    cards.fault = _locate(cards)
    cards.changes = changes.fit_changes(bundle, graph, ledger, cards.errors, cards.fault, window, config, cards.metrics)
    if service := outside.service_metric(cards, config):
        for change in cards.changes:  # a healthy run followed this change, and a service is refusing calls
            if change["fit"]["timing"] == "unknown" and change["fit"]["size"] == "yes":
                change["fit"]["size"] = "unknown"
                change["reason"] += f"; but {service['name']} at {service['component']} left its usual range"
    cards.one_source = outside.one_source(bundle, graph, ledger.first, window, config)
    cards.past = past.similar_incidents(bundle, cards.errors, cards.fault["component"], config)
    _store(cards)
    cards.outside = outside.find_outside(cards, config)
    cards.others = _other_faults(cards, config)
    return cards


def _locate(cards):
    """Where and when the fault first shows: ledger first, then errors, then missing runs, then alerts."""
    order = lambda name: cards.graph.order.get(name, 1e9)
    hop = cards.ledger.first
    if hop:
        return {
            "component": hop.between[1] if hop.kind == "transfer" else hop.name,
            "basis": "ledger",
            "onset": hop.onset,
            "onset_end": hop.onset_end,
            "last_healthy": hop.last_healthy,
        }
    found = [
        (e["component"], e["first"]) for e in cards.errors if e["level"] == "ERROR" and e["new"] and e["component"]
    ]
    basis = "errors"
    if not found:
        found, basis = (
            [(r["job"], r["ts"]) for r in cards.freshness["runs"] if r["problem"] == "missing_run"],
            "missing run",
        )
    if not found:
        unusual = min(
            (h for h in cards.ledger.hops if h.volume.get("unusual")), key=lambda h: order(h.name), default=None
        )
        if unusual:
            return _volume_fault(cards, unusual)
    if not found:
        found, basis = (
            [(m["component"], m["first"]) for m in cards.metrics if m["status"] == "outside" and m["component"]],
            "metrics",
        )
    if not found:
        found, basis = [(g["most_upstream"], g["first"]) for g in cards.alerts if g["most_upstream"]], "alerts"
    times = [e["first"] for e in cards.errors if e["level"] == "ERROR" and e["new"] and e["first"]]
    if not found:
        return {
            "component": None,
            "basis": "none",
            "onset": min(times, default=cards.signal_ts),
            "onset_end": None,
            "last_healthy": None,
        }
    component, onset = min(found, key=lambda f: order(f[0]))
    return {
        "component": component,
        "basis": basis,
        "onset": onset or min(times, default=cards.signal_ts),
        "onset_end": None,
        "last_healthy": None,
    }


def _other_faults(cards, config):
    """Steps after the first fault that lose or add records for a reason of their own. Each is tested like the first:
    a change at that very step that fits it, or one source that nearly all of its lost records belong to."""
    first, found = cards.ledger.first, []
    main = {c["id"] for c in changes.suspects(cards.changes)}
    for hop in cards.ledger.hops:
        if not first or hop is first or not hop.divergent or hop.kind != "job":
            continue
        ledger = replace(cards.ledger, first_divergent=hop.name)
        fault = {
            "component": hop.name,
            "basis": "ledger",
            "onset": hop.onset,
            "onset_end": hop.onset_end,
            "last_healthy": hop.last_healthy,
        }
        fitted = changes.fit_changes(
            cards.bundle, cards.graph, ledger, cards.errors, fault, cards.window, config, cards.metrics
        )
        here = [c for c in changes.suspects(fitted) if hop.name in c["components"] and c["id"] not in main]
        source = None if here else outside.one_source(cards.bundle, cards.graph, hop, cards.window, config)
        kind = said = None
        amount = (
            "failed with no output" if hop.status == "zero_output_job_failed" else f"{hop.abnormal} records affected"
        )
        if len(here) == 1:
            change, text = here[0], f"change {here[0]['id']}: {here[0]['summary'][:200]} ({here[0]['reason'][:300]})"
        elif source and not (cards.one_source and cards.one_source["value"] == source["value"]):
            change, text, kind = None, source["text"], "source"
        else:
            kind, said = outside.own_error(cards, hop.name, config)
            recent = [c for c in fitted if hop.name in c["components"] and c["fit"]["timing"] == "yes"]
            swamped = kind in ("service", "full") and ((first.unexplained or 0) < 0 or first.not_removed)
            if recent or swamped:  # a person has to rule out that change, or that too many records caused it
                kind = None
            failed = hop.status == "zero_output_job_failed" and first.status != hop.status and hop.n_in
            if not kind and not failed:
                continue
            change = None
            text = outside.EXPLAIN[kind].format(hop.name) if kind else "not established"
            if said is not None:
                text += f". Its log says: {cards.errors[said]['sample'][:200]}"
        ids = [
            cards.store.add("otherfault", hop.name, f"{hop.name}, {amount}. Cause: {text}", hop.path or None).id,
            cards.ids["ledger", hop.name],
        ]
        if change:
            ids.append(cards.ids["change", change["id"]])
        if said is not None:
            ids.append(cards.ids["error", said])
        found.append(
            {
                "component": hop.name,
                "change_id": change["id"] if change else None,
                "text": f"{hop.name} has a second, separate fault, {amount}. Cause: {text}"
                if change or kind
                else f"{hop.name} also {amount}. It may follow from the first fault or have a cause of its own. "
                f"Cause: {text}",
                "evidence": ids,
                "kind": kind,
            }
        )
    return found[:3]


def errors_of_others(cards):
    """Steps with a separate fault. Their errors say nothing about the first one."""
    first = cards.ledger.first
    return {o["component"] for o in cards.others} - {first.name if first else None, cards.fault["component"]}


def _volume_fault(cards, hop):
    """The first run with an unusual input, and the last run before it."""
    usual, now = hop.volume["baseline_median_in"], hop.volume["median_in"]
    runs = sorted((r for r in cards.runs if r.job == hop.name and r.when and r.n_in is not None), key=lambda r: r.when)
    start = cards.window[0]
    odd = next(
        (r for r in runs if (not start or r.when >= start) and abs(r.n_in - usual) >= abs(now - usual) / 2), None
    )
    before = [r.when for r in runs if odd and r.when < odd.when]
    return {
        "component": hop.name,
        "basis": "less input" if now < usual else "more input",
        "onset": odd.when if odd else cards.signal_ts,
        "onset_end": None,
        "last_healthy": max(before, default=None),
    }


def _edited(bundle, change, limit=800):
    """The lines that the change removed and added, if the bundle holds its diff."""
    file = next((f for f in bundle.files if change["diff_path"] and f.path == change["diff_path"]), None)
    lines = [line for hunk in hunks(file.lines) for line in hunk if line[:1] in ("+", "-")] if file else []
    text = "\n".join(lines)
    return (
        f"\nLines removed (-) and added (+) by this change:\n{text[:limit]}" + ("\n[cut]" if len(text) > limit else "")
        if lines
        else ""
    )


def _store(cards):
    add, ids, bundle = cards.store.add, cards.ids, cards.bundle

    def put(kind, key, source, text, path=None, lines=None):
        ids[kind, key] = add(kind, source, text, path, lines).id

    if bundle.signal:
        s = bundle.signal
        put(
            "signal",
            0,
            str(s.get("source") or "signal"),
            f"{s.get('ts') or ''} {s.get('type') or ''}: {s.get('message') or ''}".strip()
            + (f" [signal time {show(cards.signal_ts)}]" if cards.signal_ts else ""),
        )
    for h in cards.ledger.hops:
        text = f"{h.name}: status {', '.join(h.statuses)}; in={h.n_in} out={h.n_out}"
        text += (
            "".join(f" {k}={v}" for k, v in h.logged.items())
            + f" missing={h.missing} unexplained={h.unexplained} abnormal={h.abnormal}"
        )
        text += f"; runs checked {h.runs_checked}, abnormal {h.runs_abnormal}" + (
            f"; onset {show(h.onset)}" if h.onset else ""
        )
        text += (
            (
                f"; baseline of {h.baseline['runs']} runs, median in {plain(h.baseline['median_in'])}, median out "
                f"{plain(h.baseline['median_out'])}"
            )
            if h.baseline
            else ""
        )
        if h.volume.get("unusual"):
            text += (
                f"; unusual input volume: about {plain(h.volume['median_in'])} records per run, baseline "
                f"{plain(h.volume['baseline_median_in'])}"
            )
        spans = [n for span in h.lines for n in span]
        put(
            "ledger",
            h.name,
            "ledger",
            text + "".join(f"; {n}" for n in h.notes),
            h.path or None,
            (min(spans), max(spans)) if spans else None,
        )
    for i, e in enumerate(cards.errors):
        put("error", i, e["component"] or e["path"], errors.describe(e), e["path"], (e["line"], e["line"]))
    if s := cards.one_source:
        put("source", 0, s["value"], s["text"], s["path"], (s["line"], s["line"]))
    for i, g in enumerate(cards.alerts):
        put("alert", i, "alerts", alerts.describe(g), g["path"], (min(g["lines"]), max(g["lines"])))
    for i, m in enumerate(cards.metrics):
        put("metric", i, m["component"], metrics.describe(m), m["path"], (m["line"], m["line"]))
    for i, r in enumerate(cards.freshness["runs"]):
        put("run", i, r["job"], f"{r['job']}: {r['detail']}")
    put("sla", 0, "sla", f"SLA {cards.freshness['sla']['status']}: {cards.freshness['sla']['detail']}")
    late = cards.freshness["lateness"]
    if late["late_records"] or late["settings"]:
        rules = (
            ", ".join(
                f"{s['name']} {plain(s['minutes'])} minutes"
                + ("" if s["unit_stated"] else " (unit not stated)")
                + f" at {s['path']}:{s['line']}"
                for s in late["settings"]
            )
            or "no lateness setting found"
        )
        put("late", 0, "freshness", f"{late['late_records']} late record(s), outcome {late['outcome']}; {rules}")
    for c in cards.changes:
        fit = ", ".join(f"{k} {v}" for k, v in c["fit"].items())
        put(
            "change",
            c["id"],
            c["type"],
            f"{c['id']} at {show(c['ts'])}: {c['summary']} [{c['verdict']}; {fit}; {c['reason']}]" + _edited(bundle, c),
            c["path"],
            (c["line"], c["line"]),
        )
        for path, line in c["proof"]:
            text = next((f.lines[line - 1] for f in bundle.files if f.path == path and line <= len(f.lines)), None)
            if text:
                c.setdefault("proof_ids", []).append(add("log", path, text.strip()[:500], path, (line, line)).id)
    first = cards.fault["component"]
    if cards.graph.nodes:
        up, down = (cards.graph.upstream(first), cards.graph.downstream(first)) if first else ([], [])
        origin = "inferred from the order of log lines" if cards.graph.inferred else "from lineage data"
        put(
            "lineage",
            0,
            "lineage",
            (
                f"{len(cards.graph.nodes)} components {origin}; fault first shows at {first or 'unknown'}; upstream "
                f"{up or 'none'}; downstream {len(down)}: {down or 'none'}"
            ),
        )
    for p in cards.past:
        put(
            "past",
            p["id"],
            "past incidents",
            f"{p['id']} shares {', '.join(p['shared'][:8])}: {p['text']}",
            p["path"],
            (p["line"], p["line"]),
        )
