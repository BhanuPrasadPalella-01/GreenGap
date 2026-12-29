"""Groups related alerts by component, time and lineage, and spots duplicates and flapping."""

import re
from datetime import timedelta

from .common import parse_ts, show

CLOSED = re.compile(r"(?i)\b(?:auto[- ]?)?(?:resolved|recovered|cleared|closed|back to normal|ok)\b")


def group_alerts(bundle, graph, config):
    alerts = []
    for a in bundle.alerts:
        text = f"{a.get('name', '')} {a.get('message', '')}"
        component = graph.find(a.get("component")) or a.get("component") or next(iter(graph.named_in(text)), None)
        alerts.append(
            {
                "id": str(a.get("id") or f"{a['_path']}:{a['_line']}"),
                "ts": parse_ts(a.get("ts")),
                "component": component,
                "name": str(a.get("name") or ""),
                "message": str(a.get("message") or ""),
                "severity": a.get("severity"),
                "closed": bool(CLOSED.search(f"{a.get('status', '')} {a.get('state', '')} {text}")),
                "path": a["_path"],
                "line": a["_line"],
            }
        )
    near = timedelta(minutes=config["alerts"]["group_minutes"])
    parent = list(range(len(alerts)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i

    related = {
        n: {n, *graph.downstream(n), *graph.upstream(n)} for n in {a["component"] for a in alerts if a["component"]}
    }
    for i, a in enumerate(alerts):
        for j in range(i):
            b = alerts[j]
            in_time = not a["ts"] or not b["ts"] or abs(a["ts"] - b["ts"]) <= near
            linked = not a["component"] or not b["component"] or b["component"] in related[a["component"]]
            if in_time and linked:
                parent[root(i)] = root(j)
    groups = {}
    for i, a in enumerate(alerts):
        groups.setdefault(root(i), []).append(a)
    result = []
    for members in groups.values():
        members.sort(key=lambda a: a["ts"].timestamp() if a["ts"] else 0)
        kinds = {(a["name"] or a["message"], a["component"]) for a in members}
        last = {}
        for a in members:
            last[a["component"]] = a
        components = list(dict.fromkeys(a["component"] for a in members if a["component"]))
        result.append(
            {
                "alerts": [a["id"] for a in members],
                "components": components,
                "duplicates": len(members) - len(kinds),
                "first": members[0]["ts"],
                "last": members[-1]["ts"],
                "auto_resolved": all(a["closed"] for a in last.values()),
                "most_upstream": min(components, key=lambda c: graph.order.get(c, 1e9), default=None),
                "messages": list(dict.fromkeys(a["message"] or a["name"] for a in members))[:5],
                "path": members[0]["path"],
                "lines": [a["line"] for a in members],
            }
        )
    return sorted(result, key=lambda g: g["first"].timestamp() if g["first"] else 0)


def describe(g):
    return (
        f"{len(g['alerts'])} alert(s) {', '.join(g['alerts'][:10])} on "
        f"{', '.join(g['components']) or 'unknown components'}, from {show(g['first'])} to {show(g['last'])}, "
        f"{g['duplicates']} duplicate(s), "
        f"{'all resolved on their own' if g['auto_resolved'] else 'still open'}. Messages: "
        f"{' | '.join(g['messages'])}"
    )
