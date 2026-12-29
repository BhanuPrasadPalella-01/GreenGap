"""A small real data platform for the live demo: SQL jobs that move parcel scans through a SQLite database.

python scripts/local_platform.py start out/platform.db                  # healthy hourly runs
python scripts/local_platform.py break out/platform.db --fault join     # someone changes a job, and it runs on
python scripts/local_platform.py try-fix out/platform.db PACKAGE.json   # run the proposed fix on a copy

GreenGap never calls this script. `greengap watch` only reads the database. `try-fix` is for the person who reviews the
package: it works on a copy, and the platform itself stays as it is."""

import argparse
import difflib
import json
import random
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from greengap.sandbox import apply_diff  # noqa: E402

JOBS = [
    ("clean_scans", "scans_raw", "scans_clean"),
    ("add_zone", "scans_clean", "scans_zoned"),
    ("publish_board", "scans_zoned", "board"),
]
FILES = {
    "clean_scans": "SELECT batch, parcel_id, hub, weight\nFROM scans_raw\nWHERE parcel_id IS NOT NULL\n  AND weight > 0\n",
    "add_zone": "SELECT s.batch, s.parcel_id, s.hub, z.zone\nFROM scans_clean s\nLEFT JOIN zones z\n  ON z.hub = s.hub\n",
    "publish_board": "SELECT batch, parcel_id, hub, zone\nFROM scans_zoned\n",
}
FAULTS = {
    "filter": ("clean_scans", "weight > 0", "weight > 5", "Ignore test scans with very low weights"),
    "join": ("add_zone", "LEFT JOIN", "INNER JOIN", "Tidy up the zone lookup"),
}
HUBS = ["Chennai", "Pune", "Delhi", "Kochi", "Surat", "Indore"]
SCHEMA = """
CREATE TABLE job_runs (run_id, job, status, started_at, ended_at, input_name, input_count, output_name, output_count,
                       rejected, late, dedup_removed, filtered);
CREATE TABLE job_logs (ts, job, line);
CREATE TABLE changes (id, ts, type, author, component, files, summary, diff);
CREATE TABLE lineage (source, target);
CREATE TABLE job_files (path PRIMARY KEY, text);
CREATE TABLE zones (hub, zone);
CREATE TABLE scans_raw (batch, parcel_id, hub, weight);
CREATE TABLE scans_clean (batch, parcel_id, hub, weight);
CREATE TABLE scans_zoned (batch, parcel_id, hub, zone);
CREATE TABLE board (batch, parcel_id, hub, zone);
"""


def stamp(ts):
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def run_jobs(db, batch, when):
    """Run every job on one batch with the SQL that job_files holds now, and record what it did."""
    for step, (job, source, target) in enumerate(JOBS):
        begun = when + timedelta(minutes=2 * step)
        sql = db.execute("SELECT text FROM job_files WHERE path = ?", (f"jobs/{job}.sql",)).fetchone()[0]
        db.execute(f"DELETE FROM {target} WHERE batch = ?", (batch,))
        db.execute(f"INSERT INTO {target} SELECT * FROM ({sql}) WHERE batch = ?", (batch,))
        count = lambda table: db.execute(f"SELECT COUNT(*) FROM {table} WHERE batch = ?", (batch,)).fetchone()[0]
        db.execute(
            "INSERT INTO job_runs VALUES (?, ?, 'SUCCESS', ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL)",
            (
                f"{job}-{batch}",
                job,
                stamp(begun),
                stamp(begun + timedelta(seconds=40)),
                source,
                count(source),
                target,
                count(target),
            ),
        )
        for seconds, line in ((0, "started"), (40, f"finished, target {target}")):
            db.execute(
                "INSERT INTO job_logs VALUES (?, ?, ?)",
                (stamp(begun + timedelta(seconds=seconds)), job, f"INFO {job} {line}"),
            )


def add_batches(db, first, hours):
    for n in range(hours):
        when = first + timedelta(hours=n)
        batch, rng = when.strftime("%Y%m%d%H"), random.Random(when.toordinal() * 24 + when.hour)
        rows = [
            (
                batch,
                None if rng.random() < 0.004 else f"P{batch}{i:05d}",
                rng.choice([*HUBS, "Hosur"]),
                round(rng.uniform(0.2, 30), 1),
            )
            for i in range(rng.randint(1900, 2100))
        ]
        db.executemany("INSERT INTO scans_raw VALUES (?, ?, ?, ?)", rows)
        run_jobs(db, batch, when)


def start(path):
    if Path(path).exists():
        sys.exit(f"{path} exists already. Choose another name, or delete it yourself.")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    with sqlite3.connect(path) as db:
        db.executescript(SCHEMA)
        db.executemany(
            "INSERT INTO zones VALUES (?, ?)", [(hub, f"Z{i}") for i, hub in enumerate(HUBS, 1)]
        )  # not Hosur
        db.executemany("INSERT INTO job_files VALUES (?, ?)", [(f"jobs/{job}.sql", sql) for job, sql in FILES.items()])
        db.executemany("INSERT INTO lineage VALUES (?, ?)", [e for job, a, b in JOBS for e in ((a, job), (job, b))])
        db.execute(
            "INSERT INTO changes VALUES ('c100', ?, 'commit', 'Asha', 'publish_board', '[]', 'Fix a typo in the readme', NULL)",
            (stamp(now - timedelta(hours=6)),),
        )
        add_batches(db, now - timedelta(hours=28), 24)
    print(f"The platform ran 24 hourly batches in {path}.")


def break_it(path, fault):
    job, old, new, summary = FAULTS[fault]
    with sqlite3.connect(path) as db:
        name = f"jobs/{job}.sql"
        before = db.execute("SELECT text FROM job_files WHERE path = ?", (name,)).fetchone()[0]
        if old not in before:
            sys.exit(f"{job} is already broken in this way.")
        after = before.replace(old, new)
        diff = "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), f"a/{name}", f"b/{name}"))
        last = db.execute("SELECT MAX(started_at) FROM job_runs WHERE job = ?", (JOBS[0][0],)).fetchone()[0]
        last = datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        changed = last + timedelta(minutes=30)
        db.execute("UPDATE job_files SET text = ? WHERE path = ?", (after, name))
        db.execute(
            "INSERT INTO changes VALUES ('c207', ?, 'commit', 'Ravi', ?, ?, ?, ?)",
            (stamp(changed), job, json.dumps([name]), summary, diff),
        )
        db.execute(
            "INSERT INTO changes VALUES ('c208', ?, 'commit', 'Asha', 'publish_board', '[]', 'Rename a local variable', NULL)",
            (stamp(changed + timedelta(minutes=10)),),
        )
        add_batches(db, last + timedelta(hours=1), 3)
    print(f"Someone changed {job}, and 3 more batches ran. Every job reports SUCCESS.")


def try_fix(path, package):
    fix = json.loads(Path(package).read_text(encoding="utf-8"))["remediation"]["stop_the_leak"]
    if not fix["proposed_diff"]:
        sys.exit("This package proposes no diff.")
    with tempfile.TemporaryDirectory() as folder:
        copy = shutil.copy(path, Path(folder) / "copy.db")
        db = sqlite3.connect(copy)
        row = db.execute("SELECT text FROM job_files WHERE path = ?", (fix["file"],)).fetchone()
        fixed = apply_diff(fix["proposed_diff"], row[0]) if row else None
        if fixed is None:
            sys.exit("The diff does not fit the current file.")
        db.execute("UPDATE job_files SET text = ? WHERE path = ?", (fixed, fix["file"]))
        batches = [r[0] for r in db.execute("SELECT DISTINCT batch FROM scans_raw ORDER BY batch DESC LIMIT 3")]
        marks = ",".join("?" * len(batches))
        count = lambda table: db.execute(f"SELECT COUNT(*) FROM {table} WHERE batch IN ({marks})", batches).fetchone()[
            0
        ]
        wanted, before = count("scans_raw"), count("board")
        for batch in batches:
            run_jobs(db, batch, datetime.now(timezone.utc))
        after = count("board")
        db.close()
    print(
        f"On a copy, the last 3 batches read {wanted} scans. Before the fix {before} reached the board, after it {after}."
    )
    print("The platform itself was not changed.")
    return after > before


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["start", "break", "try-fix"])
    parser.add_argument("database")
    parser.add_argument("package", nargs="?")
    parser.add_argument("--fault", choices=FAULTS, default="join")
    args = parser.parse_args()
    if args.action == "start":
        start(args.database)
    elif args.action == "break":
        break_it(args.database, args.fault)
    elif not args.package:
        parser.error("try-fix needs the path of a package.json")
    else:
        sys.exit(0 if try_fix(args.database, args.package) else 1)
