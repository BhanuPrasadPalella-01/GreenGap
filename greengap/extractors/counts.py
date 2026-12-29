"""Reads record counts for each job run, from run records or, if those have none, from logs."""

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .common import count_kind, mentions, number, parse_ts, words

CATEGORIES = ("rejected", "late", "dedup_removed", "filtered")
FAILED = re.compile(r"(?i)^(?:fail|error|abort|cancel|killed|timed?[ _-]?out|upstream_failed)")
DEAD_LETTER = re.compile(r"(?i)(?:^|[^a-z])(?:dlq|dead|reject|quarantine|invalid|error)")
LEVELS = {"info", "warn", "warning", "error", "debug", "trace", "fatal", "critical", "notice", "severe"}
TOKEN = re.compile(
    (
        r"([A-Za-z_][\w.\-]*)(?:\s?=\s?|:\s?(?![\w.\-]+=))(\"[^\"]*\"|\d{1,3}(?:,\d{3})+(?!\d)|[^\s,;|]+)"
        r"|([A-Za-z_][\w.\-]*)"
    )
)


@dataclass
class Run:
    job: str
    run_id: str = ""
    status: str = ""
    start: datetime | None = None
    end: datetime | None = None
    n_in: int | None = None
    n_out: int | None = None
    logged: dict = field(default_factory=dict)  # category -> count, only when stated
    inputs: dict = field(default_factory=dict)  # dataset -> count or None
    outputs: dict = field(default_factory=dict)
    path: str = ""
    lines: tuple | None = None
    notes: list = field(default_factory=list)
    from_logs: bool = False

    @property
    def failed(self):
        return bool(FAILED.match(self.status))

    @property
    def when(self):
        return self.start or self.end

    @property
    def has_counts(self):
        return self.n_in is not None or self.n_out is not None or bool(self.logged)


def read_runs(bundle, config, window):
    runs = [r for r in (_from_record(rec, config) for rec in bundle.runs) if r]
    if any(r.has_counts for r in runs):
        return sorted(runs, key=_sort_key)
    from_logs = _from_logs(bundle, config, window[1], [r.job for r in runs])
    if from_logs:
        jobs_with_counts = {r.job for r in from_logs}
        return sorted([r for r in runs if r.job not in jobs_with_counts], key=_sort_key) + from_logs
    return sorted(runs, key=_sort_key)


def _sort_key(run):
    return run.when.timestamp() if run.when else 0


def _from_record(rec, config):
    job = rec.get("job") or rec.get("job_name") or rec.get("task") or rec.get("name")
    if isinstance(job, dict):
        job = job.get("name")
    if not isinstance(job, str) or not job.strip():
        return None
    run = Run(
        job.strip(),
        str(rec.get("run_id") or rec.get("id") or ""),
        str(rec.get("status") or rec.get("state") or ""),
        parse_ts(rec.get("start") or rec.get("start_time") or rec.get("ts")),
        parse_ts(rec.get("end") or rec.get("end_time")),
        path=rec["_path"],
        lines=(rec["_line"], rec["_line"]),
    )
    for key, value in rec.items():
        kind, count = count_kind(key, config["count_words"]), number(value)
        if kind and count is not None:
            if kind == "in":
                run.n_in = count
            elif kind == "out":
                run.n_out = count
            else:
                run.logged[kind] = count
    for key, target in (("inputs", run.inputs), ("outputs", run.outputs)):
        for item in rec.get(key) if isinstance(rec.get(key), list) else []:
            if isinstance(item, str):
                target[item] = None
            elif isinstance(item, dict) and isinstance(item.get("dataset") or item.get("name"), str):
                count = next(
                    (number(item[k]) for k in ("rowCount", "row_count", "rows", "count", "records") if k in item), None
                )
                target[item.get("dataset") or item["name"]] = count
    dead = [d for d in run.outputs if DEAD_LETTER.search(d)]
    if (
        dead
        and "rejected" not in run.logged
        and "late" not in run.logged
        and all(run.outputs[d] is not None for d in dead)
    ):
        run.logged["rejected"] = sum(run.outputs[d] for d in dead)
        run.notes.append(f"rejected count taken from output {', '.join(dead)}")
    main = {d: n for d, n in run.outputs.items() if d not in dead}
    for name, side in (("n_in", run.inputs), ("n_out", main)):
        if getattr(run, name) is None and side:
            if None not in side.values():
                setattr(run, name, sum(side.values()))
            elif any(n is not None for n in side.values()):
                run.notes.append(
                    f"some {'input' if name == 'n_in' else 'output'} counts are missing, so no total was computed"
                )
    return run


def _from_logs(bundle, config, reference, jobs):
    known = list(
        dict.fromkeys(
            [
                *bundle.lineage["nodes"],
                *jobs,
                *(c["component"] for c in (*bundle.changes, *bundle.alerts) if "component" in c),
            ]
        )
    )
    finished, current = [], {}
    for file in bundle.files:
        if file.section != "logs":
            continue
        for number_, line in enumerate(file.lines, 1):
            counts = _line_counts(line, config, known, file.path)
            if not counts:
                continue
            ts = parse_ts(line, reference)
            for stage, kind, value in counts:
                run = current.get(stage)
                seen = {} if run is None else {"in": run.n_in, "out": run.n_out, **run.logged}
                if (
                    run is None or run.path != file.path or seen.get(kind) is not None
                ):  # a repeated count starts a new run
                    run = current[stage] = Run(
                        stage, start=ts, path=file.path, lines=(number_, number_), from_logs=True
                    )
                    finished.append(run)
                if kind == "in":
                    run.n_in = value
                elif kind == "out":
                    run.n_out = value
                else:
                    run.logged[kind] = value
                run.lines, run.end = (run.lines[0], number_), ts or run.end
    return finished


def _line_counts(line, config, known, path):
    """[(stage, count kind, value)] stated on one log line."""
    if not any(c.isdigit() for c in line):
        return []
    brace = line.find("{")
    if brace >= 0 and line.rstrip().endswith("}"):
        try:
            data = json.loads(line[brace:])
        except (ValueError, RecursionError):
            data = None
        if isinstance(data, dict):
            stage = next((str(data[k]) for k in config["stage_keys"] if isinstance(data.get(k), str)), None) or _stem(
                path
            )
            pairs = [(count_kind(k, config["count_words"]), number(v)) for k, v in data.items()]
            return [(stage, kind, n) for kind, n in pairs if kind and n is not None]

    named = next(
        (k for k in sorted(known, key=lambda k: -len(k)) if mentions(re.sub(r"(?<!\S)[^\s=]+=\S+", " ", line), k)), None
    )
    tokens = list(TOKEN.finditer(line))
    stage, found, pending = None, [], None
    for m in tokens:
        key, value, bare = m.groups()
        if bare:
            if bare.lower() not in LEVELS and len(bare) > 1:
                pending = bare
                stage = stage or bare
            continue
        if key.lower() in config["stage_keys"]:
            stage = value.strip('"')
            named = None
            continue
        kind, count = count_kind(key, config["count_words"]), number(value.strip('"'))
        if kind and count is not None:
            if found and pending:  # "a received=5 b written=5" states two stages on one line
                stage, named = pending, None
            found.append((named or stage or _stem(path), kind, count))
        pending = None
    if found:
        return found
    nouns, result = "|".join(config["count_nouns"]), []
    for kind, verbs in config["count_verbs"].items():
        verb = "|".join(verbs)
        m = re.search(
            (
                rf"(?i)\b(?:{verb})\s+(\d[\d,]*)\s+(?:\w+\s+)?(?:{nouns})\b"
                rf"|\b(\d[\d,]*)\s+(?:\w+\s+)?(?:{nouns})\s+(?:were\s+)?(?:{verb})\b"
            ),
            line,
        )
        if m:
            result.append((named or _stage_word(line, config, path), kind, number(m[1] or m[2])))
    return result


def _stage_word(line, config, path):
    tagged = re.search(r"[\[(]([A-Za-z][\w.\-]+)[\])]|\b([A-Za-z][\w.\-]+):\s", line)
    word = tagged and (tagged[1] or tagged[2])
    return word if word and word.lower() not in LEVELS else _stem(path)


def _stem(path):
    return path.rsplit("/", 1)[-1].rsplit(".", 1)[0]


def resolve_window(bundle):
    """(start, end). Falls back to the 24 hours before the signal, then to (None, None)."""
    start, end = parse_ts(bundle.window.get("start")), parse_ts(bundle.window.get("end"))
    signal = parse_ts(bundle.signal.get("ts")) or parse_ts(bundle.signal.get("message"))
    end = end or signal or (start and start + timedelta(hours=24))
    if end and (not start or start > end):
        start = end - timedelta(hours=24)
    return start, end


def code_about(bundle, component):
    """Code and config files that name this component in their path or text."""
    return [
        f
        for f in bundle.files
        if f.section == "code"
        and words(component)
        and (mentions(f.path, component) or any(mentions(line, component) for line in f.lines))
    ]
