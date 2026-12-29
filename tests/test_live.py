"""The live platform is read and never written, and a proposed fix is tried on a copy."""

import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from greengap import cli, live
from greengap.run import run_incident
from greengap.sandbox import apply_diff, try_on_copy

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "local_platform.py"
DIFF = "--- a/x.yaml\n+++ b/x.yaml\n@@ -1,2 +1,2 @@\n a: 1\n-b: 2\n+b: {}\n"


def platform(*args):
    return subprocess.run([sys.executable, SCRIPT, *map(str, args)], capture_output=True, text=True, check=True).stdout


@pytest.fixture(params=["join", "filter"])
def broken(request, tmp_path):
    path = tmp_path / "platform.db"
    platform("start", path)
    db = live.connect(path)
    assert live.find_signal(db) is None  # a healthy platform raises no signal
    db.close()
    platform("break", path, "--fault", request.param)
    return path


def test_live_fault_is_found_read_only_and_its_fix_works_on_a_copy(broken, tmp_path):
    before = hashlib.sha256(broken.read_bytes()).hexdigest()
    db = live.connect(broken)
    folder = live.export(db, live.find_signal(db), tmp_path / "out")
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        db.execute("DELETE FROM changes")
    db.close()
    package = run_incident(folder, tmp_path / "out", "none")
    assert package["diagnosis"]["root_cause"]["change_id"] == "c207"
    assert all(t["passed"] for t in package["remediation"]["stop_the_leak"]["tried_on_copy"])
    saved = tmp_path / "out" / package["incident_id"] / "package.json"
    assert json.loads(saved.read_text()) == package
    assert "The platform itself was not changed" in platform("try-fix", broken, saved)
    assert hashlib.sha256(broken.read_bytes()).hexdigest() == before


def test_a_platform_cannot_name_files_outside_the_folder(tmp_path):
    with pytest.raises(ValueError, match="outside"):
        live._write(tmp_path / "in", "../escaped.txt", "x")


def test_diff_is_tried_on_a_copy():
    assert apply_diff(DIFF.format(3), "a: 1\nb: 2\n") == "a: 1\nb: 3\n"
    assert [t["passed"] for t in try_on_copy(DIFF.format(3), "x.yaml", "a: 1\nb: 2\n")] == [True, True]
    assert [t["passed"] for t in try_on_copy(DIFF.format("["), "x.yaml", "a: 1\nb: 2\n")] == [True, False]
    assert [t["passed"] for t in try_on_copy(DIFF.format(3), "x.yaml", "a: 1\nb: 9\n")] == [False]
    assert [t["passed"] for t in try_on_copy(DIFF.format(3), "x.yaml", None)] == [False]


def test_a_fix_for_an_unreadable_file_is_kept():
    broken, tagged = "a: 1\nb: [\n", "a: !Ref z\nb: 2\n"
    repair = "--- a/x.yaml\n+++ b/x.yaml\n@@ -1,2 +1,2 @@\n a: 1\n-b: [\n+b: 2\n"
    assert [t["passed"] for t in try_on_copy(repair, "x.yaml", broken)] == [True, True]
    tag = "--- a/x.yaml\n+++ b/x.yaml\n@@ -1,2 +1,2 @@\n a: !Ref z\n-b: 2\n+b: 3\n"
    assert [t["passed"] for t in try_on_copy(tag, "x.yaml", tagged)] == [True, True]


LAST = "(SELECT MAX(rowid) FROM job_runs)"


@pytest.mark.parametrize(
    "sql,rc,said",
    [
        (f"UPDATE job_runs SET status='FAILED', output_count=NULL WHERE rowid={LAST}", 0, "publish_board failed"),
        (f"UPDATE job_runs SET status='FAILED', output_count=NULL, input_count=NULL WHERE rowid={LAST}", 0, "failed"),
        (f"UPDATE job_runs SET status='RUNNING', ended_at=NULL, output_count=NULL WHERE rowid={LAST}", 0, "normal"),
        (f"UPDATE job_runs SET input_count=0, output_count=0 WHERE rowid={LAST}", 0, "read 0 records"),
        (f"UPDATE job_runs SET status='FAILED', started_at='soon' WHERE rowid={LAST}", 2, "cannot be read"),
        ("DROP TABLE job_runs", 2, "no such table"),
    ],
)
def test_watch_handles_odd_run_records(tmp_path, capsys, sql, rc, said):
    path = tmp_path / "platform.db"
    platform("start", path)
    with sqlite3.connect(path) as db:
        db.execute(sql)
    db.close()
    try:
        code = cli.main(["watch", str(path), "--once", "--out", str(tmp_path / "out")])
    except SystemExit as stop:
        code = stop.code
    shown = capsys.readouterr()
    assert code == rc and said in shown.out + shown.err


@pytest.mark.parametrize("seconds", ["0", "-1", "x"])
def test_watch_interval_is_checked(seconds):
    with pytest.raises(SystemExit):
        cli.main(["watch", "x.db", "--every", seconds])


def test_a_second_look_leaves_nothing_from_the_first(broken, tmp_path):
    for text in ("old", None):
        with sqlite3.connect(broken) as db:
            db.execute("DELETE FROM job_logs WHERE job = 'ghost'")
            if text:
                db.execute("INSERT INTO job_logs VALUES ('2026-01-01T00:00:00Z', 'ghost', 'INFO old')")
        db.close()
        reader = live.connect(broken)
        folder = live.export(reader, live.find_signal(reader), tmp_path / "out")
        reader.close()
        assert (folder / "logs" / "ghost.log").exists() is bool(text)
