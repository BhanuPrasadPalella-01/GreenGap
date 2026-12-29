"""The live platform is read and never written, and a proposed fix is tried on a copy."""

import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from greengap import live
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
