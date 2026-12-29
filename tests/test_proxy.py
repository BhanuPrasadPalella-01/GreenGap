import json

import pytest

from greengap.security.mask import Masker
from greengap.tools.proxy import ToolProxy
from greengap.trace import Trace


@pytest.fixture
def setup(tmp_path):
    calls = []

    def search(pattern: str, limit: int = 5):
        calls.append(pattern)
        return [f"password=hunter2 {pattern}"]

    def get_item(id: str):
        raise KeyError(id)

    trace = Trace(Masker(), tmp_path / "run")
    return ToolProxy({"search": search, "get_item": get_item}, trace), trace, calls, tmp_path / "run" / "trace.jsonl"


@pytest.mark.parametrize(
    "name",
    ["write_file", "delete_file", "run_shell", "apply_patch", "http_post", "restart_job", "getattr; rm", "", None],
)
def test_non_read_calls_are_blocked_and_logged(setup, name):
    proxy, _, calls, path = setup
    assert proxy.call(name, {"path": "x"})["ok"] is False
    assert calls == [] and len(proxy.attempted_writes) == 1
    assert json.loads(path.read_text())["event"] == "attempted_write"


def test_write_tools_cannot_be_registered():
    with pytest.raises(ValueError):
        ToolProxy({"write_file": print}, Trace(Masker()))


def test_read_call_passes_and_trace_is_masked(setup):
    proxy, _, _, path = setup
    assert proxy.call("search", {"pattern": "load"})["ok"]
    assert "hunter2" not in path.read_text()


@pytest.mark.parametrize(
    "name,args",
    [
        ("search", ["a"]),
        ("search", {"pattern": ["a"]}),
        ("search", {}),
        ("search", {"x": 1}),
        ("search", "a"),
        ("read_logs", {}),
        ("get_item", {"id": "EV-1"}),
    ],
)
def test_bad_model_input_returns_an_error_and_is_not_called_a_write(setup, name, args):
    proxy, _, _, _ = setup
    assert proxy.call(name, args)["ok"] is False
    assert proxy.attempted_writes == []


def test_numeric_search_no_longer_crashes(setup):
    proxy, _, calls, _ = setup
    assert proxy.call("search", {"pattern": 650})["ok"] and calls == ["650"]
