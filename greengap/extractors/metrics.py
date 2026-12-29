"""Compares each metric inside the window with its own earlier values."""

from .common import band, parse_ts, real, show, plain


def check_metrics(bundle, window, config):
    rules, series, result = config["metrics"], {}, []
    for row in bundle.metrics:
        ts, value = parse_ts(row.get("ts") or row.get("timestamp") or row.get("time")), real(row.get("value"))
        if value is not None:
            series.setdefault(
                (str(row.get("component") or ""), str(row.get("metric") or row.get("name") or "")), []
            ).append((ts, value, row["_path"], row["_line"]))
    for (component, metric), points in series.items():
        dated = sorted((p for p in points if p[0]), key=lambda p: p[0])
        before = [p for p in dated if window[0] and p[0] < window[0]]
        inside = [p for p in dated if window[0] and window[0] <= p[0] <= window[1]]
        if not inside:
            continue
        card = {
            "component": component,
            "metric": metric,
            "points": len(inside),
            "path": inside[0][2],
            "baseline": None,
            "status": "no_baseline",
            "peak": None,
            "first": None,
        }
        if len(before) >= rules["min_baseline_points"]:
            values = [p[1] for p in before]
            centre, allowed = band(values, rules["mad_k"], 0)
            allowed = max(
                allowed, rules["min_relative_change"] * abs(centre), max(values) - centre, centre - min(values)
            )
            odd = [p for p in inside if abs(p[1] - centre) > allowed]
            peak = max(inside, key=lambda p: abs(p[1] - centre))
            card.update(
                baseline={"median": centre, "low": centre - allowed, "high": centre + allowed, "points": len(before)},
                status="outside" if odd else "inside",
                peak=peak[1],
                first=odd[0][0] if odd else None,
                line=peak[3],
            )
        else:
            card["line"] = inside[-1][3]
            card["peak"] = inside[-1][1]
        result.append(card)
    return sorted(result, key=lambda c: (c["status"] != "outside", c["first"].timestamp() if c["first"] else 0))


def describe(c):
    if not c["baseline"]:
        return (
            f"{c['component']} {c['metric']}: latest value {plain(c['peak'])} over {c['points']} point(s), no "
            f"baseline available"
        )
    b = c["baseline"]
    since = f", first outside at {show(c['first'])}" if c["first"] else ""
    return (
        f"{c['component']} {c['metric']}: furthest value {plain(c['peak'])}, normal range {plain(b['low'])} to "
        f"{plain(b['high'])} from {b['points']} earlier point(s), {c['status']} the range{since}"
    )
