"""Causes that no change of ours explains: a service that refuses or fails, or trouble with a single source."""

import re
from collections import defaultdict

from .common import mentions, parse_ts
from .counts import _line_counts

PAIR = r"\"?[A-Za-z][\w.\-]*\"?\s*[=:]\s*\d+\b"
GROUP = re.compile(rf"{PAIR}(?:[,;\s]+{PAIR})+")
COUNT = re.compile(r"\"?([A-Za-z][\w.\-]*)\"?\s*[=:]\s*(\d+)\b")
LABEL = re.compile(r"\"?([A-Za-z_]+)\"?\s*[=:]\s*\"?([A-Za-z][\w\-]*)")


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
                lead = re.search(r"([A-Za-z]\w*)\W*$", line[: group.start()])
                found.append((("list", lead[1] if lead else ""), pairs))
            counts = [n for _, kind, n in _line_counts(line, config, known, file.path) if kind == category]
            if len(counts) == 1:
                found += [(("label", field), [(value, counts[0])]) for field, value in LABEL.findall(line)]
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
        if n < rules["min_share"] * total or n < rules["min_growth"] * usual or not _is_source(bundle, hop, value):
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


def _is_source(bundle, hop, value):
    """True if another place gives this value to a field, as in site=X. A reject reason has no such place."""
    label = re.compile(rf"[=:]\s*\"?{re.escape(value)}\b")
    return any(
        file.section in ("logs", "code") and not mentions(file.path, hop.name) and any(map(label.search, file.lines))
        for file in bundle.files
    )


def find_outside(cards, config):
    """{"component", "text", "ids", "kind"} or None. A change that can explain the same thing always comes first."""
    fault, graph = cards.fault["component"], cards.graph
    if not fault:
        return None
    open_changes = [c for c in cards.changes if c["verdict"] != "cleared"]
    if any(c["fit"]["size"] == "yes" or c["link"] for c in open_changes):
        return None
    for i, e in enumerate(cards.errors):
        place, last = e["component"], cards.fault["onset_end"] or cards.fault["onset"]
        if (
            not (e["new"] and e["level"] == "ERROR" and place)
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
        return {
            "kind": "service",
            "component": place,
            "ids": [cards.ids["error", i]],
            "text": f"A service that {place} depends on is failing or refusing requests, and no recent change here "
            f"explains it: {e['sample'][:250]}",
        }
    if source := cards.one_source:
        if not any(mentions(c["text"], source["value"]) for c in open_changes):
            return {
                "kind": "source",
                "component": fault,
                "ids": [cards.ids["source", 0]],
                "text": f"The trouble is limited to one source, and no change here names it: {source['text']}",
            }
    return None
