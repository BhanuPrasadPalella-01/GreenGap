"""Every file of an incident is read in full or reported, and an answer key never becomes evidence."""

import importlib.util
import json
import shutil
import time
from pathlib import Path

import httpx
import pytest

from greengap.agent.llm import Client, LLMError
from greengap.bundle.loader import MAX_FILE_BYTES, load
from greengap.config import settings
from greengap.run import run_incident
from greengap.security.readonly import hash_bundle, is_answer_file

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location("round1", ROOT / "greengap_round1" / "agent.py")
round1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(round1)


@pytest.fixture
def folder(tmp_path):
    return Path(shutil.copytree(ROOT / "incidents" / "INC-AE98B", tmp_path / "case"))


def status(folder):
    return {r["path"]: r["status"] for r in load(folder).reading}


def test_every_file_has_a_status(folder):
    (folder / "logs/cut.log").write_bytes(b"a" * (MAX_FILE_BYTES + 1))
    (folder / "logs/broken.log").write_bytes(b"caf\xe9 closed")
    (folder / "photo.bin").write_bytes(b"\0\1")
    seen = status(folder)
    files = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    assert set(seen) == files
    assert seen["logs/cut.log"] == seen["logs/broken.log"] == "partial"
    assert seen["photo.bin"] == "not read" and seen["answer.json"] == "left out" and seen["manifest.json"] == "read"


def test_a_file_that_was_not_read_in_full_limits_confidence(folder, tmp_path):
    assert run_incident(folder, tmp_path / "a", "none")["diagnosis"]["confidence"] == "High"
    (folder / "logs/broken.log").write_bytes(b"caf\xe9 closed")
    package = run_incident(folder, tmp_path / "b", "none")
    assert package["diagnosis"]["confidence"] == "Medium"
    assert "Files read in full" in (tmp_path / "b" / package["incident_id"] / "report.html").read_text()


@pytest.mark.parametrize(
    "name", ["Answers.JSON", "answer_key.md", "ground-truth.yaml", "solution.txt", "answers/a.log"]
)
def test_an_answer_key_under_another_name_stays_out(folder, name):
    (folder / name).parent.mkdir(exist_ok=True)
    before = hash_bundle(folder, portable=True)
    (folder / name).write_text("the cause is zebra-crossing")
    bundle = load(folder)
    assert not any("zebra" in line for f in bundle.files for line in f.lines)
    assert hash_bundle(folder, portable=True) == before


@pytest.mark.parametrize("name", ["answering_service.log", "answers.py", "expected_results.csv", "solutions_team.md"])
def test_ordinary_files_are_not_mistaken_for_an_answer_key(name):
    assert not is_answer_file(name)


def test_the_time_limit_includes_the_wait_for_the_first_word():
    class Slow(httpx.SyncByteStream):
        def __iter__(self):
            for _ in range(50):
                time.sleep(0.1)
                yield b'{"message": {"content": "x"}}\n'

    def reply(request):
        time.sleep(1.2)
        return httpx.Response(200, stream=Slow())

    config = json.loads(json.dumps(settings()["llm"]))
    client = Client("ollama", config, httpx.MockTransport(reply))
    start = time.monotonic()
    with pytest.raises(LLMError, match="time limit"):
        client.chat([{"role": "user", "content": "hi"}], deadline=start + 2)
    assert time.monotonic() - start < 2.6


FINAL = {"final": {"verdict": "real_incident", "claims": [{"text": "x", "evidence": ["E0"]}]}}


def level1(tmp_path, *steps, files):
    folder = tmp_path / "one"
    folder.mkdir()
    for name, text in {"signal.txt": "rows are missing", **files}.items():
        (folder / name).write_text(text)
    seen, queue = [], list(steps)

    def llm(messages):
        seen.append(messages[-1]["content"])
        return json.dumps(queue.pop(0) if len(queue) > 1 else queue[0]), 1

    return round1.investigate(folder, llm), seen


def read(name):
    return {"thought": "", "tool": "read_file", "arg": name}


def test_level_1_rejects_an_answer_until_every_part_of_every_file_was_read(tmp_path):
    files = {"a.log": "x" * 6001, "b.txt": "b", "answer.txt": "the key"}
    search = {"thought": "", "tool": "search", "arg": "b"}
    report, seen = level1(
        tmp_path, FINAL, search, read("a.log"), read("b.txt"), FINAL, read("a.log#2"), FINAL, files=files
    )
    refused = [s for s in seen if s.startswith("Not accepted yet")]
    assert len(refused) == 2 and "b.txt" in refused[0] and refused[1].endswith("first: a.log#2")
    assert report["result"]["verdict"] == "real_incident" and report["files_not_read"] == []
    assert not any("answer.txt" in s or "the key" in s for s in seen)


def test_level_1_without_reading_ends_as_insufficient_evidence(tmp_path):
    report, _ = level1(tmp_path, read("c.txt"), FINAL, files={"b.txt": "b"})
    assert report["result"]["verdict"] == "insufficient_evidence" and report["files_not_read"] == ["b.txt"]
