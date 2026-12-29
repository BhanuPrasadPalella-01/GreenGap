"""Causes that no change of ours explains: a service that refuses or fails, or trouble with a single source."""

import re
from collections import defaultdict

from .common import mentions, parse_ts
from .counts import _line_counts

EXPLAIN = {
    "left behind": "{} waits for something that an earlier run left behind",
    "expired": "Something that {} needs to sign in or connect has expired",
    "full": "A disk that {} writes to is full",
    "service": "A service that {} depends on is failing or not answering",
    "clock": "A clock that {} relies on is wrong",
}
# names are bounded and start at a word edge, so that a crafted line cannot stall a run
PAIR = r"\"?(?<![\w.\-])[A-Za-z][\w.\-]{0,80}\"?\s{0,3}[=:]\s{0,3}\d{1,18}\b"
GROUP = re.compile(rf"{PAIR}(?:[,;\s]{{1,5}}{PAIR})+")
COUNT = re.compile(r"\"?(?<![\w.\-])([A-Za-z][\w.\-]{0,80})\"?\s{0,3}[=:]\s{0,3}(\d{1,18})\b")
FILE = re.compile(r"(?<![\w/])([A-Za-z]{2,12})[_\-.]\d[\w\-]{0,80}\.[a-z]{2,8}(?:\.gz)?\b")
LOST = re.compile(
    r"(?i)\b(\d{1,18})\s{1,3}(?:\w{1,40}\s{1,3})?"
    r"(?:refused|rejected|dropped|skipped|discarded|too late|invalid|set aside|not ok)\b"
)
LABEL = re.compile(r"(?<![A-Za-z_])([A-Za-z_]{1,80})\"?\s{0,3}[=:]\s{0,3}\"?([A-Za-z][\w\-]{0,80})")

REASON = re.compile(r"(?i)reason|error|code|type|rule|status|cause|kind|check|field|because")


def one_source(bundle, graph, hop, window, config):
    """The one value, such as a site or a partner, that nearly all extra lost records belong to, or None.

    Logs state it as a list of counts by value, or as one count for each value on lines of their own."""
    if not hop or len(hop.anomalous) != 1 or not window[0]:
        return None
    (category, lost), rules, known = *hop.anomalous.items(), config["outside"], [hop.name, *graph.nodes]
    tables = defaultdict(lambda: {"now": defaultdict(int), "before": defaultdict(int), "times": [set(), set()]})
    where = {}
    for file in bundle.files:
        if file.section != "logs":
            continue
        for number, line in enumerate(file.lines, 1):
            ts = parse_ts(line, window[1])
            if not ts or ts > window[1] or not (mentions(file.path, hop.name) or mentions(line, hop.name)):
                continue
            found = []
            for group in GROUP.finditer(line):
                pairs = [(name, int(n)) for name, n in COUNT.findall(group[0])]
                lead = re.search(r"([A-Za-z]\w*)\W*$", line[max(0, group.start() - 100) : group.start()])
                found.append((("list", lead[1] if lead else ""), pairs))
            counts = [n for _, kind, n in _line_counts(line, config, known, file.path) if kind == category]
            if len(counts) == 1:
                found += [(("label", field), [(value, counts[0])]) for field, value in LABEL.findall(line)]
            if (name := FILE.search(line)) and (n := LOST.search(line)):  # one line for each file of a site or partner
                found.append((("file", ""), [(name[1], int(n[1]))]))
            for key, pairs in found:
                current = ts >= window[0]
                table = tables[key]
                table["times"][not current].add(ts)
                for value, n in pairs:
                    table["now" if current else "before"][value] += n
                    if current and n:
                        where.setdefault((key, value), (file.path, number))
    for key, table in tables.items():
        total = sum(table["now"].values())
        if len({*table["now"], *table["before"]}) < 2 or not lost <= total * (1 + rules["total_margin"]):
            continue
        if total > lost * (1 + rules["total_margin"]):
            continue
        value, n = max(table["now"].items(), key=lambda x: x[1])
        now, before = (len(t) for t in table["times"])
        usual = table["before"][value] / before * now if before else 0
        if (
            n < rules["min_share"] * total
            or n < rules["min_growth"] * usual
            or not (key[0] == "file" or _is_source(bundle, hop, value, key[1] if key[0] == "list" else ""))
        ):
            continue
        path, line = where[key, value]
        return {
            "value": value,
            "category": category,
            "path": path,
            "line": line,
            "text": f"{n} of {total} {category.replace('_', ' ')} records at {hop.name} belong to one source, {value}",
        }
    return None


def _is_source(bundle, hop, value, lead):
    """True if another place gives this value to a field, as in site=X. A reject reason has no such place.
    A list "by depot: X=3" and a field "depot=X" of the same step also name a place."""
    if lead and not REASON.search(lead):
        same = re.compile(
            rf"(?<![A-Za-z]){re.escape(lead)}\"?\s{{0,3}}[=:]\s{{0,3}}\"?{re.escape(value)}(?![\w\-])", re.I
        )
        if any(file.section == "logs" and any(map(same.search, file.lines)) for file in bundle.files):
            return True
    label = re.compile(rf"[=:]\s*\"?{re.escape(value)}\b")
    return any(
        file.section in ("logs", "code") and not mentions(file.path, hop.name) and any(map(label.search, file.lines))
        for file in bundle.files
    )


def service_metric(cards, config):
    """A metric at the fault or above it that left its range and is named after refused or failed calls, or None."""
    near = {cards.fault["component"], *cards.graph.upstream(cards.fault["component"] or "")}
    for i, m in enumerate(cards.metrics):
        words = re.sub(r"[_\-.]", " ", m["metric"])
        place = cards.graph.find(m["component"])
        if m["status"] == "outside" and place in near and re.search(config["triage"]["service_failure"], words, re.I):
            return {"component": place, "index": i, "name": m["metric"], "peak": m["peak"]}
    return None


def foreign_service(cards, config):
    """A new refusal or failure at the faulty step, while a metric of a system that is no job of ours and that no
    change names left its range. That holds even if a change was made at the step shortly before."""
    fault, jobs = cards.fault["component"], {h.name for h in cards.ledger.hops}
    error = next(
        (
            i
            for i, e in enumerate(cards.errors)
            if e["new"] and e["level"] == "ERROR" and e["component"] == fault
            if re.search(config["triage"]["service_failure"], e["sample"], re.I)
        ),
        None,
    )
    metric = next(
        (
            i
            for i, m in enumerate(cards.metrics)
            if m["status"] == "outside" and m["peak"] > m["baseline"]["high"]
            if not {m["component"], cards.graph.find(m["component"])} & {*jobs, fault}
            if not any(mentions(c["text"], m["component"]) for c in cards.changes if c["verdict"] != "cleared")
        ),
        None,
    )
    if error is None or metric is None:
        return None
    m, e = cards.metrics[metric], cards.errors[error]
    return {
        "kind": "service",
        "component": fault,
        "ids": [cards.ids["error", error], cards.ids["metric", metric]],
        "text": f"A service that {fault} depends on is failing: {m['metric']} of {m['component']} reached {m['peak']}, "
        f"and the step reports {e['sample'][:200]}",
    }


def own_error(cards, step, config):
    """(kind, index of the error) for a new error of this step that explains itself, else (None, its first new error)."""
    mine = [(i, e) for i, e in enumerate(cards.errors) if e["new"] and e["level"] == "ERROR" and e["component"] == step]
    kinds = {**config["triage"]["self_explaining"], "service": config["triage"]["service_failure"]}
    for kind, pattern in kinds.items():
        for i, e in mine:
            if re.search(pattern, e["sample"], re.I):
                return kind, i
    return None, mine[0][0] if mine else None


def find_outside(cards, config):
    """{"component", "text", "ids", "kind"} or None. A change that can explain the same thing always comes first."""
    fault, graph = cards.fault["component"], cards.graph
    if not fault:
        return None
    open_changes = [c for c in cards.changes if c["verdict"] != "cleared"]
    if any(c["fit"]["size"] == "yes" or c["link"] for c in open_changes):
        return None
    if foreign := foreign_service(cards, config):
        return foreign
    metric = service_metric(cards, config)
    if metric and not any(c["fit"]["location"] != "no" and c["fit"]["timing"] == "yes" for c in open_changes):
        return {
            "kind": "service",
            "component": metric["component"],
            "ids": [cards.ids["metric", metric["index"]]],
            "text": f"A service that {metric['component']} depends on is failing or refusing requests, and no recent "
            f"change here explains it: {metric['name']} reached {metric['peak']}",
        }
    for i, e in enumerate(cards.errors):
        place, last = e["component"], cards.fault["onset_end"] or cards.fault["onset"]
        if (
            not (e["new"] and place and (e["level"] == "ERROR" or e["count"] >= config["outside"]["min_warnings"]))
            or place != fault
            and (place not in graph.upstream(fault) or not e["first"] or not last or e["first"] > last)
            or not re.search(config["triage"]["service_failure"], e["sample"], re.I)
        ):
            continue
        reach = {place, *graph.upstream(place)}
        if any(
            c["fit"]["timing"] == "yes" and (not c["components"] or reach & {*c["components"]}) for c in open_changes
        ):
            continue
        job = place if any(h.name == place for h in cards.ledger.hops) else fault
        return {
            "kind": "service",
            "component": job,
            "ids": [cards.ids["error", i]],
            "text": f"A service that {job} depends on is failing or refusing requests, and no recent change here "
            f"explains it: {e['sample'][:250]}",
        }
    for i, e in enumerate(cards.errors):
        if not (e["new"] and e["component"] == fault) or e["level"] != "ERROR" and not cards.fault["basis"] == "ledger":
            continue
        kind = next(
            (k for k, p in config["triage"]["self_explaining"].items() if re.search(p, e["sample"], re.I)), None
        )
        # a change at the step just before the onset has to be ruled out by a person
        if kind and not any(c["fit"]["location"] != "no" and c["fit"]["timing"] == "yes" for c in open_changes):
            return {
                "kind": kind,
                "component": fault,
                "ids": [cards.ids["error", i]],
                "text": f"{EXPLAIN[kind].format(fault)}, and no recent change here explains it: {e['sample'][:250]}",
            }
    if source := cards.one_source:
        if not any(mentions(c["text"], source["value"]) for c in open_changes):
            # a metric that left its range above the fault shows where the bad records come from
            above = [
                (cards.graph.find(m["component"]), cards.ids["metric", i])
                for i, m in enumerate(cards.metrics)
                if m["status"] == "outside" and cards.graph.find(m["component"]) in graph.upstream(fault)
            ]
            return {
                "kind": "source",
                "component": above[0][0] if above else fault,
                "ids": [cards.ids["source", 0], *(i for _, i in above[:1])],
                "text": f"The trouble is limited to one source, and no change here names it: {source['text']}",
            }
    return None
