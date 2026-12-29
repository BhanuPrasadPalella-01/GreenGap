"""Reads a running data platform through a read-only connection and turns an abnormal signal into an incident folder.

The platform keeps its run records, logs, changes, lineage and job files in one SQLite database. SQLite opens it with
mode=ro, so the database itself refuses every write. The incident folder goes to out/live/, never to the platform."""

import json
import shutil
import sqlite3
from datetime import timedelta
from pathlib import Path
from statistics import median

from .bundle.loader import safe_id
from .extractors.common import band, parse_ts

COUNTS = ("rejected", "late", "dedup_removed", "filtered")
MIN_BASELINE, TOLERANCE = 5, 0.05


def connect(path):
    db = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")  # every query sees the same moment, also while the platform writes
    return db


def find_signal(db):
    """The first job, in the order of its runs, whose latest runs failed or keep a share of records unlike before."""
    runs = {}
    # a run without an end is still going, so its counts say nothing yet
    for row in db.execute("SELECT * FROM job_runs WHERE ended_at IS NOT NULL ORDER BY started_at, rowid"):
        runs.setdefault(row["job"], []).append(row)
    for job, rows in runs.items():
        share = [
            r["output_count"] / r["input_count"] if r["input_count"] and r["output_count"] is not None else None
            for r in rows
        ]
        odd = len(rows)
        while odd > MIN_BASELINE:  # walk back from the latest run to the last normal one
            known = [s for s in share[: odd - 1] if s is not None]
            if len(known) < MIN_BASELINE:
                break
            centre, allowed = band(known, 4, TOLERANCE)
            now = share[odd - 1]
            # a job that always had input and now reads nothing has a problem, whatever its status says
            starved = rows[odd - 1]["input_count"] == 0 and median(r["input_count"] or 0 for r in rows[: odd - 1]) > 0
            fine = now is None or abs(now - centre) <= allowed
            if rows[odd - 1]["status"] == "SUCCESS" and fine and not starved:
                break
            odd -= 1
        bad = rows[odd:]
        if bad:
            read, wrote = (sum(r[k] or 0 for r in bad) for k in ("input_count", "output_count"))
            failed = any(r["status"] != "SUCCESS" for r in bad)
            return {
                "job": job,
                "first": bad[0]["started_at"],
                "last": max(r["ended_at"] for r in rows),
                "message": f"{job} failed"
                if failed
                else f"{job} read {read} records and wrote {wrote} in its last runs",
            }
    return None


def export(db, signal, out):
    """Write the platform's records about the last days as an incident folder, and return its path."""
    start, end = parse_ts(signal["first"]), parse_ts(signal["last"])
    if not start or not end:
        raise ValueError(f"the runs of {signal['job']} have times that cannot be read")
    name = safe_id(f"LIVE-{start:%Y%m%d-%H%M}")
    root = Path(out) / "live" / "incidents" / name
    if root.exists():  # what an earlier look wrote here must not mix with this one
        shutil.rmtree(root)
    root.mkdir(parents=True, mode=0o700)  # this copy is not masked yet
    stamp = lambda ts: ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = {
        "incident_id": name,
        "signal": {"type": "row_count", "source": "greengap watch", "message": signal["message"], "ts": signal["last"]},
        "window": {"start": stamp(start - timedelta(minutes=1)), "end": stamp(end + timedelta(minutes=1))},
        "business": {"unit": "records"},
    }
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    runs = [
        {
            "run_id": r["run_id"],
            "job": r["job"],
            "status": r["status"],
            "start": r["started_at"],
            "end": r["ended_at"],
            "inputs": [{"dataset": r["input_name"], "rowCount": r["input_count"]}],
            "outputs": [{"dataset": r["output_name"], "rowCount": r["output_count"]}],
            **{k: r[k] for k in COUNTS if r[k] is not None},
        }
        for r in db.execute("SELECT * FROM job_runs ORDER BY started_at, rowid")
    ]
    _jsonl(root / "runs.jsonl", runs)
    for f in db.execute("SELECT path, text FROM job_files"):
        _write(root / "repo_snapshot", f["path"], f["text"])
    changes = []
    for c in db.execute("SELECT * FROM changes ORDER BY ts"):
        entry = {k: c[k] for k in ("id", "ts", "type", "author", "component", "summary")}
        try:
            entry["files"] = json.loads(c["files"] or "[]")
        except ValueError:  # the diff still names the file
            entry["files"] = []
        if c["diff"]:
            entry["diff_path"] = f"repo_snapshot/changes/{safe_id(c['id'])}.diff"
            _write(root, entry["diff_path"], c["diff"])
        changes.append(entry)
    _jsonl(root / "changes.jsonl", changes)
    edges = [[e["source"], e["target"]] for e in db.execute("SELECT source, target FROM lineage")]
    (root / "lineage.json").write_text(json.dumps({"edges": edges}), encoding="utf-8")
    logs = {}
    for line in db.execute("SELECT ts, job, line FROM job_logs ORDER BY ts, rowid"):
        logs.setdefault(safe_id(line["job"]), []).append(f"{line['ts']} {line['line']}")
    for job, lines in logs.items():
        _write(root, f"logs/{job}.log", "\n".join(lines) + "\n")
    return root


def _write(root, name, text):
    """Paths come from the platform, so a path that would leave the folder is refused."""
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"the platform names a file outside the incident folder: {name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _jsonl(path, records):
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
