import builtins
import io
import json
import os
import pathlib
import shutil

import pytest

from greengap.bundle import loader
from greengap.bundle.loader import load, safe_id
from greengap.security.readonly import hash_bundle

LEVEL1 = pathlib.Path(__file__).parent / "fixtures" / "level1"


def everything(bundle):
    shown = {k: v for k, v in vars(bundle).items() if k not in ("masker", "files")}
    return json.dumps(shown, default=str) + "\n".join(f.path + "\n".join(f.lines) for f in bundle.files)


def test_native_bundle(bundle_dir):
    b = load(bundle_dir)
    assert (b.format, b.incident_id, b.signal["message"], b.gaps) == ("greengap", "INC-TEST", "gap", [])
    assert [len(x) for x in (b.alerts, b.runs, b.changes, b.metrics, b.past_incidents)] == [1] * 5
    assert b.lineage["edges"] == [["a", "stage"], ["stage", "b"]]
    assert b.runs[0]["_path"] == "runs.jsonl" and b.metrics[0]["_line"] == 2
    assert {f.section for f in b.files} == {
        "manifest",
        "alerts",
        "runs",
        "changes",
        "past_incidents",
        "metrics",
        "lineage",
        "logs",
        "code",
        "tickets",
    }


def test_everything_in_memory_is_masked_across_files(bundle_dir):
    text = everything(load(bundle_dir))
    assert "hunter2xyz" not in text and "Jane" not in text
    log = next(f for f in load(bundle_dir).files if f.section == "logs")
    assert log.lines[1:3] == ["09:02 login <SECRET_1> failed", "09:03 <NAME_1> retried"]


def test_injection_in_a_json_escape_is_flagged(bundle_dir):
    flags = {(f["source"], f["pattern"]) for f in load(bundle_dir).security_flags}
    assert flags == {("changes.jsonl", p) for p in ("override_instructions", "approval_request", "hidden_unicode")}


@pytest.mark.parametrize("name", ["missing_records", "misleading_change", "false_alarm", "permissions"])
def test_level1_samples_load(name):
    b = load(LEVEL1 / name)
    assert b.format == "level1" and b.signal["ts"] and b.security_flags == []
    assert "no runs provided" in b.gaps


def test_level1_text_files_become_records():
    b = load(LEVEL1 / "misleading_change")
    assert b.lineage["edges"][1] == ["ingest", "window"]
    assert [c["ts"] for c in b.changes] == ["2026-12-22 08:50", "2026-12-22 09:30"]


def test_hash_is_unchanged_by_loading_and_catches_every_kind_of_change(bundle_dir):
    before = hash_bundle(bundle_dir)
    assert load(bundle_dir).hash_before == before == hash_bundle(bundle_dir)
    log = bundle_dir / "logs" / "stage.log"
    original = log.read_text()
    log.write_text(original.replace("start", "stars"))
    assert hash_bundle(bundle_dir) != before
    log.write_text(original)
    assert hash_bundle(bundle_dir) == before
    (bundle_dir / "extra").mkdir()
    assert hash_bundle(bundle_dir) != before
    (bundle_dir / "extra").rmdir()
    log.rename(log.with_name("renamed.log"))
    assert hash_bundle(bundle_dir) != before


def test_answer_key_is_never_opened(bundle_dir, monkeypatch):
    opened = []

    def spy(real):
        def wrapper(file, *args, **kwargs):
            opened.append(str(file))
            return real(file, *args, **kwargs)

        return wrapper

    monkeypatch.setattr(builtins, "open", spy(builtins.open))
    monkeypatch.setattr(io, "open", spy(io.open))
    monkeypatch.setattr(os, "open", spy(os.open))
    b = load(bundle_dir)
    assert any(p.endswith("manifest.json") for p in opened)  # proves the spy sees pathlib reads
    assert not [p for p in opened if p.endswith("answer.json")]
    assert "DO-NOT-READ" not in everything(b)


def test_broken_files_become_gaps(bundle_dir):
    (bundle_dir / "alerts.jsonl").write_text('{"id": "A1"}\nnot json\n[1]\n')
    (bundle_dir / "lineage.json").write_text("{broken")
    (bundle_dir / "metrics.csv").write_text("ts,component\na,b,c\nd,e\n")
    (bundle_dir / "manifest.json").write_text('{"incident_id": "X", "signal": "just text"}')
    (bundle_dir / "logs" / "bin.log").write_bytes(b"\0\1\2")
    (bundle_dir / "logs" / "latin.log").write_bytes(b"caf\xe9 failed\n")
    shutil.rmtree(bundle_dir / "tickets")
    (bundle_dir / "runs.jsonl").unlink()
    b = load(bundle_dir)
    assert len(b.alerts) == 1 and len(b.metrics) == 1
    text = "\n".join(b.gaps)
    for part in (
        "alerts.jsonl line 2",
        "alerts.jsonl line 3",
        "lineage.json: invalid",
        "metrics.csv line 2",
        "'signal' is not an object",
        "bin.log: binary",
        "no runs provided",
        "no signal provided",
    ):
        assert part in text


def test_symlink_out_of_the_bundle_is_not_followed(bundle_dir, tmp_path):
    (tmp_path / "private.txt").write_text("OUTSIDE")
    (bundle_dir / "logs" / "link.log").symlink_to(tmp_path / "private.txt")
    b = load(bundle_dir)
    assert "OUTSIDE" not in everything(b) and any("symbolic link" in g for g in b.gaps)


def test_large_file_is_cut_and_reported(bundle_dir, monkeypatch):
    monkeypatch.setattr(loader, "MAX_FILE_BYTES", 10_000)
    (bundle_dir / "logs" / "big.log").write_text("x y\n" * 2_600)
    assert any("big.log: only the first" in g for g in load(bundle_dir).gaps)


def test_unknown_layout_uses_the_generic_adapter(tmp_path):
    (tmp_path / "alerting").mkdir()
    (tmp_path / "alerting" / "alerts.json").write_text('{"alerts": [{"id": 1}, {"id": 2}]}')
    (tmp_path / "deployments.json").write_text('[{"id": "d1"}]')
    (tmp_path / "service_dependencies.json").write_text('{"edges": [{"from": "a", "to": "b"}]}')
    (tmp_path / "app.log").write_text("ERROR\n")
    (tmp_path / "job.sql").write_text("select 1\n")
    b = load(tmp_path)
    assert b.format == "generic" and len(b.alerts) == 2 and len(b.changes) == 1 and b.lineage["edges"] == [["a", "b"]]
    assert {f.path: f.section for f in b.files}["job.sql"] == "code"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("../../etc/x", "etc_x"),
        ("decisions", "decisions_"),
        ("Live", "Live_"),
        ("..", "incident"),
        ("a/b\\c", "a_b_c"),
        ("INC-7", "INC-7"),
    ],
)
def test_incident_id_is_a_safe_folder_name(text, expected):
    assert safe_id(text) == expected


@pytest.mark.parametrize(
    "lineage",
    [
        '{"chain": 5, "edges": 7, "nodes": 1.5}',
        '{"chain": [["a"], "b", "c"], "edges": [[1, 2], null], "nodes": [{"id": [1]}, null]}',
        "[" * 3000 + "]" * 3000,
        '{"a":' * 900 + "1" + "}" * 900,
        "[]",
        "null",
        "3",
    ],
)
def test_malformed_lineage_never_crashes(bundle_dir, lineage):
    (bundle_dir / "lineage.json").write_text(lineage)
    (bundle_dir / "runs.jsonl").write_text(lineage)
    b = load(bundle_dir)
    assert all(isinstance(n, str) for n in b.lineage["nodes"])


def test_wrongly_typed_fields_are_dropped(bundle_dir):
    (bundle_dir / "changes.jsonl").write_text(
        '{"id": 7, "component": true, "files": "a.sql"}\n{"id": [], "component": 5, "files": [1, "b.sql"]}\n'
    )
    first, second = load(bundle_dir).changes
    assert first["id"] == "7" and "component" not in first and first["files"] == ["a.sql"]
    assert "id" not in second and second["component"] == "5" and second["files"] == ["b.sql"]
