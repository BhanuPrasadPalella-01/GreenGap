"""Watermarks, late data, missing or slow runs, and the SLA."""

import re
from datetime import timedelta
from statistics import median

from .common import band, parse_ts, real, show

LATENESS = re.compile(
    (
        r"(?i)\b(allowed[_ ]?lateness|watermark\w*|max[_ ]?delay"
        r"|late[_ ]?threshold)\b[^\n\d=:(]{0,30}[=:(\s]\s*[\"']?(\d+)\s*[\"']?\s*(ms|milliseconds?|s|secs?|seconds?"
        r"|m|mins?|minutes?|h|hrs?|hours?)?\b"
    )
)
ROUTED = re.compile(r"(?i)\b(?:side[_ ]?output|dead[_ -]?letter|dlq|late[_ ]?(?:output|topic|table|data[_ ]?sink))\b")
DROPPED = re.compile(r"(?i)\b(?:dropped[_ ]?late|late[_ ]?dropped|(?:drop|discard)\w*[^\n]{0,20}\blate)\b")
UNIT = {"ms": 1 / 60000, "s": 1 / 60, "m": 1, "h": 60}


def check_freshness(bundle, runs, ledger, window, signal_ts, config):
    return {
        "lateness": _lateness(bundle, ledger),
        "runs": _cadence(runs, window, config),
        "sla": _sla(bundle, runs, ledger, window, signal_ts),
    }


def _lateness(bundle, ledger):
    settings, routed, dropped = [], [], []
    for file in bundle.files:
        if file.section not in ("code", "logs"):
            continue
        for number, line in enumerate(file.lines, 1):
            for m in LATENESS.finditer(line):
                unit = (m[3] or "m" if not m[1].lower().endswith("ms") else "ms").lower()
                unit = "ms" if unit.startswith(("ms", "mil")) else unit[0]
                settings.append(
                    {
                        "name": m[1],
                        "minutes": round(int(m[2]) * UNIT[unit], 3),
                        "unit_stated": bool(m[3]),
                        "path": file.path,
                        "line": number,
                    }
                )
            if ROUTED.search(line) and re.search(r"(?i)\blate", line):
                routed.append((file.path, number))
            if DROPPED.search(line):
                dropped.append((file.path, number))
    late = sum(h.logged.get("late", 0) for h in ledger.hops)
    outcome = (
        "none"
        if not late
        else "recoverable"
        if routed and not dropped
        else "dropped"
        if dropped and not routed
        else "unknown"
    )
    return {"late_records": late, "outcome": outcome, "settings": settings[:10], "proof": (routed or dropped)[:3]}


def _cadence(runs, window, config):
    found = []
    if not window[0]:
        return found
    for job in dict.fromkeys(r.job for r in runs):
        mine = sorted((r for r in runs if r.job == job and r.start and not r.from_logs), key=lambda r: r.start)
        before = [r for r in mine if r.start < window[0]]
        inside = [r for r in mine if window[0] <= r.start <= window[1]]
        if len(before) < config["ledger"]["min_baseline_runs"]:
            continue
        gap = median((b.start - a.start).total_seconds() for a, b in zip(before, before[1:]))
        last = (inside or before)[-1].start
        silent = (window[1] - last).total_seconds()
        if gap > 0 and silent > 2 * gap:
            found.append(
                {
                    "job": job,
                    "problem": "missing_run",
                    "detail": f"no run started after {show(last)}; it normally starts every {gap / 60:.0f} minutes",
                    "ts": last + timedelta(seconds=gap),
                }
            )
        times = [(r.end - r.start).total_seconds() for r in before if r.end]
        slow = [
            r
            for r in inside
            if r.end and times and (r.end - r.start).total_seconds() > sum(band(times, 5, max(60, median(times))))
        ]
        if slow:
            took = max((r.end - r.start).total_seconds() for r in slow)
            found.append(
                {
                    "job": job,
                    "problem": "slow_run",
                    "detail": (
                        f"a run took {took / 60:.1f} minutes; the baseline median is {median(times) / 60:.1f} minutes"
                    ),
                    "ts": slow[0].start,
                }
            )
    return found


def _sla(bundle, runs, ledger, window, signal_ts):
    """Reads a deadline, a freshness limit or a completeness target from business.sla."""
    sla = bundle.business.get("sla")
    if not isinstance(sla, dict) or not sla:
        return {"status": "unknown", "detail": "no SLA was provided"}
    now, checks = signal_ts or window[1], []
    for key, value in sla.items():
        name, amount = key.lower(), real(value)
        if "complete" in name and amount is not None and ledger.hops:
            target = amount * 100 if amount <= 1 else amount
            seen = [h for h in ledger.hops if h.kind == "job" and h.n_in]
            if seen and ledger.status in ("divergent", "balanced"):
                kept = 1.0
                for h in seen:
                    bad = sum(h.anomalous.values()) + max(h.unexplained or 0, 0)
                    kept *= 1 - min(bad / h.n_in, 1)
                checks.append(
                    (
                        "breached" if kept * 100 < target else "met",
                        f"completeness is {kept * 100:.2f}%, target {target:g}%",
                    )
                )
        elif "deadline" in name or name.endswith(("_by", "due")):
            due = parse_ts(value, now)
            if due and now:
                late = [r for r in runs if r.end and r.end > due and (not window[0] or r.end >= window[0])]
                trouble = ledger.status in ("divergent", "job_failed") or any(
                    r.failed for r in runs if r.when and window[0] and r.when >= window[0]
                )
                state = (
                    "breached" if now > due and (trouble or late) else "at_risk" if trouble and now <= due else "met"
                )
                checks.append((state, f"deadline is {show(due)}, signal time is {show(now)}"))
        elif amount is not None and any(w in name for w in ("fresh", "delay", "lag", "latency", "stale")):
            limit = (
                amount / 60
                if name.endswith(("_s", "_sec", "_seconds"))
                else amount * 60
                if name.endswith(("_h", "_hours"))
                else amount
            )
            done = [r.end for r in runs if r.end and not r.failed and now and r.end <= now]
            if done:
                age = (now - max(done)).total_seconds() / 60
                checks.append(
                    (
                        "breached" if age > limit else "at_risk" if age > 0.8 * limit else "met",
                        f"last successful run ended {age:.0f} minutes before the signal, limit {limit:g} minutes",
                    )
                )
    if not checks:
        return {"status": "unknown", "detail": "an SLA was provided but the data to check it was not"}
    status = next(s for s in ("breached", "at_risk", "met") if s in {c[0] for c in checks})
    return {"status": status, "detail": "; ".join(f"{d} ({s.replace('_', ' ')})" for s, d in checks)}
