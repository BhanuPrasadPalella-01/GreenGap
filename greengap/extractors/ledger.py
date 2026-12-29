"""Conservation ledger: how many records entered and left each hop, and where the rest went.

logged_loss  = rejected + late + dedup_removed + filtered
expected_out = in - logged_loss
unexplained  = expected_out - out     positive: vanished without a log, negative: excess
missing      = in - out
"""

import math
import re
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from statistics import median

from .common import band, mentions, show
from .counts import CATEGORIES, code_about

MIN_WEIGHT = 0.05  # share of the largest loss that a step needs to count as the first one
DIVERGENT = ("logged_loss", "unlogged_leak", "excess", "zero_output_job_failed")


@dataclass
class Hop:
    name: str
    kind: str = "job"  # "job", or "transfer" between two jobs
    status: str = "unknown"
    statuses: list = field(default_factory=list)
    n_in: int | None = None
    n_out: int | None = None
    logged: dict = field(default_factory=dict)
    missing: int | None = None
    unexplained: int | None = None  # raw, before any of it is attributed to a change
    anomalous: dict = field(default_factory=dict)  # category -> records outside the normal rate
    not_removed: dict = field(default_factory=dict)  # category -> records it normally removes but did not
    legitimate: dict = field(default_factory=dict)
    runs_checked: int = 0
    runs_abnormal: int = 0
    onset: datetime | None = None
    onset_end: datetime | None = None
    last_healthy: datetime | None = None
    baseline: dict = field(default_factory=dict)
    volume: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)
    between: list = field(default_factory=list)
    path: str = ""
    lines: list = field(default_factory=list)

    @property
    def divergent(self):
        return self.status in DIVERGENT

    @property
    def abnormal(self):
        """Records that are missing or in excess for no legitimate reason."""
        if self.status == "zero_output_job_failed":
            return 0
        return abs(self.unexplained or 0) + sum(self.anomalous.values()) + sum(self.not_removed.values())


@dataclass
class Ledger:
    status: str  # divergent, balanced, job_failed, not_applicable, unavailable
    hops: list
    first_divergent: str | None = None
    notes: list = field(default_factory=list)

    def hop(self, name):
        return next((h for h in self.hops if h.name == name), None)

    @property
    def first(self):
        return self.hop(self.first_divergent) if self.first_divergent else None

    @property
    def abnormal_total(self):
        return sum(h.abnormal for h in self.hops if h.divergent)

    def unexplained_pct(self, attributed=0):
        """Share of the abnormal records with neither a log category nor an attributed cause."""
        total = self.abnormal_total
        unlogged = sum(
            abs(h.unexplained or 0) for h in self.hops if h.divergent and h.status != "zero_output_job_failed"
        )
        return round(100 * max(unlogged - attributed, 0) / total, 2) if total else 0.0

    def to_dict(self):
        return {
            "status": self.status,
            "first_divergent_hop": self.first_divergent,
            "abnormal_records": self.abnormal_total,
            "unexplained_pct_before_attribution": self.unexplained_pct(),
            "notes": self.notes,
            "hops": [
                {
                    **asdict(h),
                    "onset": show(h.onset) if h.onset else None,
                    "onset_end": None,
                    "last_healthy": show(h.last_healthy) if h.last_healthy else None,
                }
                for h in self.hops
            ],
        }


def build_ledger(bundle, runs, graph, window, config):
    rules = config["ledger"]
    if not runs or not any(r.has_counts for r in runs):
        failed = [r for r in runs if r.failed and _in_window(r, window)]
        if failed:
            hops = [_failed_hop(r) for r in failed]
            return _finish(hops, graph, ["no record counts are available; the ledger only shows failed jobs"])
        return Ledger("unavailable", [], notes=["no record counts in run records or logs"])

    if any(r.from_logs for r in runs):
        _carry_between_stages([r for r in runs if r.from_logs], graph, bundle)
    hops, notes = [], []
    for job in dict.fromkeys(r.job for r in runs):
        mine = [r for r in runs if r.job == job]
        current = [r for r in mine if _in_window(r, window)] if window[0] else mine[-1:]
        if not current:
            notes.append(f"{job}: no run inside the incident window")
            continue
        chosen = {id(r) for r in current}
        earlier = [r for r in mine if id(r) not in chosen and not (r.when and window[1] and r.when > window[1])]
        hops.append(_job_hop(job, current, earlier, bundle, config, rules))
    hops += _transfer_hops(runs, window, rules)
    return _finish(hops, graph, notes)


def _in_window(run, window):
    if not window[0] or not run.when:
        return True
    return (run.end or run.when) >= window[0] and run.when <= window[1]


def _finish(hops, graph, notes):
    def position(hop):
        if hop.kind == "transfer":
            return graph.order.get(hop.between[0], 1e9) + 0.5
        return graph.order.get(hop.name, 1e9)

    hops.sort(key=position)
    everything = [h for h in hops if h.divergent]
    largest = max(map(_weight, everything), default=0)
    # a few odd records upstream do not explain a loss many times larger
    bad = [h for h in everything if _weight(h) >= MIN_WEIGHT * largest]
    # the first point of divergence: prefer a hop with no divergent hop upstream of it
    first = next((h for h in bad if not any(o is not h and _above(o, h, graph) for o in bad)), bad[0] if bad else None)
    if bad:
        status = "job_failed" if all(h.status == "zero_output_job_failed" for h in bad) else "divergent"
    elif any(h.status == "balanced" for h in hops):
        status = "balanced"
    elif any(h.status == "not_applicable" for h in hops):
        status = "not_applicable"
    else:
        status = "unavailable"
        notes.append("counts are too incomplete to check any hop")
    return Ledger(status, hops, first.name if first else None, notes)


def _weight(hop):
    return (hop.n_in or 0) if hop.status == "zero_output_job_failed" else hop.abnormal


def _above(a, b, graph):
    left = a.between[0] if a.kind == "transfer" else a.name
    right = b.between[1] if b.kind == "transfer" else b.name
    return right in graph.downstream(left) and left not in graph.downstream(right)


def _failed_hop(run):
    return Hop(
        run.job,
        status="zero_output_job_failed",
        statuses=["zero_output_job_failed"],
        n_in=run.n_in,
        n_out=run.n_out or 0,
        runs_checked=1,
        runs_abnormal=1,
        onset=run.start or run.end,
        onset_end=run.end,
        path=run.path,
        lines=[run.lines] if run.lines else [],
        notes=["the job failed and wrote nothing, so records are undelivered, not lost"],
    )


def _rates(runs, category):
    return [
        r.logged.get(category, 0) / r.n_in
        for r in runs
        if r.n_in and (category in r.logged or r.logged or r.n_out is not None)
    ]


def _main_input(current, earlier):
    """Runs that count only the input whose size the output follows, if a job also reads a lookup table."""
    whole = [r for r in earlier if len(r.inputs) > 1 and r.n_out and not r.failed and None not in r.inputs.values()]
    for name in whole[-1].inputs if len(whole) >= 5 else ():
        rows = [r.inputs.get(name) or 0 for r in whole]
        fits = [abs(n - sum(r.logged.values()) - r.n_out) <= 0.005 * n for n, r in zip(rows, whole)]
        if sum(fits) >= 0.9 * len(fits) and len(set(rows)) > 1:
            narrow = lambda r: replace(r, n_in=r.inputs[name]) if r.inputs.get(name) is not None else r
            return [narrow(r) for r in current], [narrow(r) for r in earlier], name
    return current, earlier, None


def _job_hop(job, current, earlier, bundle, config, rules):
    current, earlier, main = _main_input(current, earlier)
    healthy_all = [r for r in earlier if r.n_in and r.n_out is not None and not r.failed]
    healthy = healthy_all[-rules["baseline_runs"] :]
    enough = len(healthy) >= rules["min_baseline_runs"]
    files = code_about(bundle, job)
    reshapes = any(re.search(config["reshaping_words"], line, re.I) for f in files for line in f.lines)
    hop = Hop(job, runs_checked=len(current), path=current[-1].path)
    if not enough:
        hop.notes.append(
            "no baseline available" if not healthy else f"only {len(healthy)} earlier runs, too few for a baseline"
        )

    if main:
        hop.notes.append(f"counted against {main}, the input that the output usually follows")

    results = []
    for run in current:
        result = _assess(run, healthy if enough else [], files, reshapes, bundle, config, rules, hop)
        results.append((run, result))
    abnormal = [(r, x) for r, x in results if x["statuses"] and x["statuses"][0] in DIVERGENT]
    # a usual rate that the code does not declare is no onset if other runs left the usual rate or failed
    strong = [(r, x) for r, x in abnormal if not (x["usual_rate"] and x["statuses"] == ["logged_loss"])]
    if 0 < len(strong) < len(abnormal):
        for _, x in abnormal:
            if x["usual_rate"] and x["statuses"] == ["logged_loss"]:
                x["legitimate"], x["anomalous"], x["statuses"] = x["anomalous"], {}, ["balanced"]
        abnormal = strong
    # a failed run whose retry succeeded delivered its records after all
    recovered = [
        id(r)
        for r, x in abnormal
        if x["statuses"] == ["zero_output_job_failed"]
        and any(o.when and r.when and o.when > r.when and not o.failed and o.n_out for o, _ in results)
    ]
    if recovered:
        abnormal = [(r, x) for r, x in abnormal if id(r) not in recovered]
        results = [(r, x) for r, x in results if id(r) not in recovered]
        hop.notes.append(f"{len(recovered)} failed run(s) were followed by a successful run")
    shown = abnormal or [(r, x) for r, x in results if x["statuses"]] or results

    hop.runs_abnormal = len(abnormal)
    hop.lines = [r.lines for r, _ in shown if r.lines]
    for run, _ in shown:
        hop.notes += [n for n in run.notes if n not in hop.notes]
    if all(r.n_in is not None for r, _ in shown):
        hop.n_in = sum(r.n_in for r, _ in shown)
    if all(r.n_out is not None for r, _ in shown):
        hop.n_out = sum(r.n_out for r, _ in shown)
    for category in CATEGORIES:
        counts = [r.logged[category] for r, _ in shown if category in r.logged]
        if counts:
            hop.logged[category] = sum(counts)
    for name in ("anomalous", "legitimate", "not_removed"):
        for _, x in shown:
            for category, n in x[name].items():
                getattr(hop, name)[category] = getattr(hop, name).get(category, 0) + n
    if hop.n_in is not None and hop.n_out is not None:
        hop.missing = hop.n_in - hop.n_out
    if all(x["unexplained"] is not None for _, x in shown):
        hop.unexplained = sum(x["unexplained"] for _, x in shown)
    order = [
        "unlogged_leak",
        "excess",
        "logged_loss",
        "zero_output_job_failed",
        "balanced",
        "not_applicable",
        "unknown",
    ]
    hop.statuses = sorted({s for _, x in shown for s in x["statuses"]}, key=order.index) or ["unknown"]
    hop.status = hop.statuses[0]
    if hop.divergent and len(abnormal) < len(results):
        hop.statuses = [s for s in hop.statuses if s in DIVERGENT]
    if abnormal:
        times = [r for r, _ in abnormal if r.when]
        if times:
            first = min(times, key=lambda r: r.when)
            hop.onset, hop.onset_end = first.when, first.end or first.when
            good = [
                r.when
                for r in (*healthy, *(r for r, x in results if x["statuses"] == ["balanced"]))
                if r.when and r.when < first.when
            ]
            hop.last_healthy = max(good, default=None)
    if enough:
        volumes = [r.n_in for r in healthy]
        centre, allowed = band(volumes, rules["mad_k"], rules["volume_tolerance"] * median(volumes))
        hop.baseline = {"runs": len(healthy), "median_in": centre, "median_out": median(r.n_out for r in healthy)}
        seen = [r.n_in for r, _ in results if r.n_in is not None]
        pairs = _same_time_of_day([r for r, _ in results if r.n_in is not None], healthy_all)
        if pairs:  # a quiet night is no baseline for a busy morning
            seen, usual = [now for now, _ in pairs], [then for _, then in pairs]
            centre, allowed = band(usual, 0, rules["volume_tolerance"] * median(usual))
        if seen:
            typical = median(seen)
            hop.volume = {
                "median_in": typical,
                "baseline_median_in": centre,
                "unusual": abs(typical - centre) > allowed,
            }
    return hop


def _same_time_of_day(current, earlier):
    """[(records now, records in the latest run at the same time of day)], or [] if most runs have no such partner."""
    clock = lambda r: r.when.hour * 60 + r.when.minute
    current, earlier = [r for r in current if r.when], [r for r in earlier if r.when]
    if len({clock(r) // 30 for r in current}) < 3:
        return []
    pairs = []
    for run in current:
        same = [r for r in earlier if abs(clock(r) - clock(run)) <= 10]
        if same:
            pairs.append((run.n_in, max(same, key=lambda r: r.when).n_in))
    return pairs if len(pairs) >= 0.7 * len(current) else []


def _assess(run, healthy, files, reshapes, bundle, config, rules, hop):
    result = {
        "usual_rate": True,
        "statuses": [],
        "unexplained": None,
        "anomalous": {},
        "legitimate": {},
        "not_removed": {},
    }
    if run.failed and not run.n_out:
        result["statuses"] = ["zero_output_job_failed"]
        hop.notes.append("the job failed and wrote nothing, so records are undelivered, not lost")
        return result
    if run.failed:
        hop.notes.append("the job failed after writing part of its output")

    floor = rules["min_abnormal_rate"]
    for category in CATEGORIES:
        count = run.logged.get(category)
        if healthy and run.n_in:
            rates = _rates(healthy, category)
            centre, allowed = band(rates, rules["mad_k"], max(floor, 0.5 * median(rates))) if rates else (0, floor)
            if any(rates):  # small counts vary by about their square root
                allowed = max(allowed, 4 * math.sqrt(max(sum(rates) / len(rates) * run.n_in, 1)) / run.n_in)
            rate = (count or 0) / run.n_in
            if (
                category in ("dedup_removed", "filtered")
                and count is not None
                and centre > floor
                and rate < centre - max(allowed, 0.8 * centre)
            ):
                result["not_removed"][category] = round(centre * run.n_in) - count
                hop.notes.append(
                    (
                        f"{category} normally removes about {centre:.2%} of input but removed {rate:.2%}; the "
                        f"excess is an estimate"
                    )
                )
            if not count:
                continue
            if rate > centre + allowed:
                result["anomalous"][category] = count
                result["usual_rate"] = False
                hop.notes.append(f"{category} rate is {rate:.2%}, baseline median is {centre:.2%}")
            elif files and not any(
                re.search(config["category_words"][category], line, re.I) for f in files for line in f.lines
            ):
                result["anomalous"][category] = count
                hop.notes.append(
                    f"{category} is at its usual rate, but the code and config we have for this job do not declare it"
                )
            else:
                result["legitimate"][category] = count
                hop.notes.append(
                    f"{category} is inside its baseline"
                    + ("" if files else "; no code or config was available to confirm that it is declared")
                )
        elif count:
            touched = _touched_by_change(bundle, run.job, category, config)
            result["usual_rate"] = False
            if category in ("rejected", "late") or touched:
                result["anomalous"][category] = count
                hop.notes.append(
                    f"{category} > 0 with no baseline available"
                    + (f", and change {touched} touches it" if touched else "")
                )
            else:
                result["legitimate"][category] = count
                hop.notes.append(f"{category} accepted as intended, but there is no baseline to check its rate")

    if run.n_in is None or run.n_out is None:
        result["statuses"] = ["logged_loss"] if result["anomalous"] else ["unknown"]
        hop.notes.append("input or output count is missing, so unlogged loss cannot be checked")
        return result

    logged = sum(run.logged.values())
    raw = run.n_in - logged - run.n_out
    if healthy:
        ratios = [(r.n_out + sum(r.logged.values())) / r.n_in for r in healthy]
        centre, allowed = band(ratios, rules["mad_k"], 0)
        conserving = abs(centre - 1) <= 0.005 and allowed <= 0.005
        if conserving:
            limit = max(allowed, abs(centre - 1)) * run.n_in
            unexplained = raw if abs(raw) > limit else 0
            if raw and not unexplained:
                hop.notes.append(f"a gap of {raw} records is inside the usual variation")
        else:
            expected = round(centre * run.n_in) - logged
            unexplained = expected - run.n_out
            usual, spread = band([r.n_out for r in healthy], rules["mad_k"], 0)
            # a job that writes one row per customer writes as many rows on a quiet day
            typical = median(r.n_in for r in healthy)
            fixed_size = abs(run.n_in - typical) > rules["volume_tolerance"] * typical and abs(
                run.n_out - usual
            ) <= max(min(spread, 0.1 * usual), rules["ratio_tolerance"] * usual)
            if fixed_size or abs(unexplained) <= max(allowed, rules["ratio_tolerance"] * centre) * run.n_in:
                unexplained = 0
            hop.notes.append(
                f"this job usually writes {centre:.3f} rows per input row, so its gap is an estimate from that ratio"
            )
    elif reshapes or len(run.inputs) > 1 or len(run.outputs) > 1:
        result["statuses"] = ["logged_loss"] if result["anomalous"] else ["not_applicable"]
        hop.notes.append(
            "this job joins, aggregates or fans out, and there is no baseline, so in and out cannot be compared"
        )
        return result
    else:
        unexplained = raw
    result["unexplained"] = unexplained
    if unexplained > 0:
        result["statuses"].append("unlogged_leak")
    if unexplained < 0 or result["not_removed"]:
        result["statuses"].append("excess")
    if result["anomalous"]:
        result["statuses"].append("logged_loss")
    result["statuses"] = result["statuses"] or ["balanced"]
    return result


def _touched_by_change(bundle, job, category, config):
    for change in bundle.changes:
        text = f"{change.get('summary', '')} {change.get('files', '')}"
        if (mentions(str(change.get("component", "")), job) or mentions(text, job)) and re.search(
            config["category_words"][category], text, re.I
        ):
            return change.get("id")
    return None


def _carry_between_stages(runs, graph, bundle):
    """Log stages often state one count. Take the missing one from the neighbour that states it."""
    by_job = {}
    for run in runs:
        by_job.setdefault(run.job, []).append(run)

    def neighbours(job, step):
        near = graph.parents(job) if step < 0 else graph.children(job)
        return [by_job[n] for n in near if n in by_job]

    order = sorted(by_job, key=lambda j: graph.order.get(graph.find(j) or j, 1e9))
    for job in order:
        for other in neighbours(job, 1):
            if len(neighbours(job, 1)) == len(neighbours(other[0].job, -1)) == 1 and len(other) == len(by_job[job]):
                for run, after in zip(by_job[job], other):
                    if run.n_out is None and after.n_in is not None:
                        run.n_out = after.n_in
                        run.notes.append(f"output count taken from the input of {after.job}")
    for job in order:
        for other in neighbours(job, -1):
            if len(neighbours(job, -1)) == 1 and len(other) == len(by_job[job]):
                for run, before in zip(by_job[job], other):
                    count = before.n_out if before.n_out is not None else before.n_in if not before.logged else None
                    if run.n_in is None and count is not None:
                        run.n_in = count
                        run.notes.append(
                            f"input count taken from {'the output of ' if before.n_out is not None else ''}{before.job}"
                        )
                    if before.n_out is None and run.n_in is not None:
                        before.n_out = run.n_in
                        before.notes.append(f"output count taken from the input of {run.job}")
    ends = [j for j in order if not neighbours(j, 1)]
    stated = re.search(
        r"(?i)\b(?:destination|target|sink|written|loaded)\s*[=:]\s*(\d[\d,]*)", str(bundle.signal.get("message", ""))
    )
    if stated and len(ends) == 1 and by_job[ends[0]][-1].n_out is None:
        by_job[ends[0]][-1].n_out = int(stated[1].replace(",", ""))
        by_job[ends[0]][-1].notes.append("output count taken from the signal")


def _transfer_hops(runs, window, rules):
    """Records lost after one job wrote a dataset and before the next job read it."""
    hops, usual = [], {}
    writers = [(r, d, n) for r in runs for d, n in r.outputs.items() if n is not None and not r.failed]
    for run in runs:
        for dataset, read in run.inputs.items():
            if read is None or run.failed:
                continue
            before = [
                (w, n)
                for w, d, n in writers
                if d == dataset and w.when and run.when and w.when <= run.when and w.job != run.job
            ]
            if not before:
                continue
            writer, wrote = max(before, key=lambda x: x[0].when)
            key = (writer.job, dataset, run.job)
            if not (window[0] and _in_window(run, window)):
                usual.setdefault(key, []).append(wrote == read)
                continue
            history = usual.get(key, [])
            if wrote != read and (not history or sum(history) / len(history) >= 0.8):
                gap = wrote - read
                status = "unlogged_leak" if gap > 0 else "excess"
                hops.append(
                    Hop(
                        f"{dataset} ({writer.job} to {run.job})",
                        "transfer",
                        status,
                        [status],
                        wrote,
                        read,
                        missing=gap,
                        unexplained=gap,
                        runs_checked=1,
                        runs_abnormal=1,
                        onset=run.when,
                        onset_end=run.end or run.when,
                        between=[writer.job, run.job],
                        path=run.path,
                        lines=[x for x in (writer.lines, run.lines) if x],
                        notes=[] if history else ["no baseline available for this dataset"],
                    )
                )
    merged = {}
    for hop in hops:  # one row per dataset link, summed over the window
        if hop.name in merged:
            first = merged[hop.name]
            for name in ("n_in", "n_out", "missing", "unexplained", "runs_checked", "runs_abnormal"):
                setattr(first, name, getattr(first, name) + getattr(hop, name))
            first.lines += hop.lines
        else:
            merged[hop.name] = hop
    return list(merged.values())
