import http.client
import json
import re
import threading
from html.parser import HTMLParser
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from greengap import cli, decisions
from greengap.package.render import render, waterfall, write_report
from greengap.package.schema import SCHEMA_FILE, Package, schema_text
from greengap.run import run_incident
from greengap.server import following, groups, make_server, picks

LEVEL1 = Path(__file__).parent / "fixtures" / "level1"
NAMES = ["misleading_change", "missing_records", "permissions", "false_alarm"]
EVIL = "<script>alert(1)</script><img src=x onerror=alert(2)> \" ' {{ 7*7 }} \u202eevil"


@pytest.fixture
def out(tmp_path):
    run_incident(LEVEL1 / "misleading_change", tmp_path / "out", "none")
    return tmp_path / "out"


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags, self.ids, self.links, self.text = [], [], [], ""
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        self.ids += [attrs["id"]] if "id" in attrs else []
        self.links += [attrs["href"]] if tag == "a" else []

    def handle_data(self, data):
        self.text += data


def page(folder, out, **kw):
    return Page(render(out, folder, **kw))


# --- the package


def test_schema_file_is_up_to_date():
    assert SCHEMA_FILE.read_text() == schema_text(), "run python -m greengap.package.schema"


@pytest.mark.parametrize("name", NAMES)
def test_every_package_is_valid_and_undecided(tmp_path, name):
    result = run_incident(LEVEL1 / name, tmp_path, "none")
    saved = json.loads((tmp_path / name / "package.json").read_text())
    assert saved == result and Package.model_validate(saved)
    assert saved["decision"] == {"options": ["APPROVE", "REJECT", "REQUEST_MORE_INVESTIGATION"], "chosen": None}
    assert saved["remediation"]["status"] == "NOT APPLIED" and saved["summary"]["is_real_incident"] is (
        name != "false_alarm"
    )
    assert not (tmp_path / "decisions").exists()  # a run never decides


def test_masked_values_are_counted(tmp_path):
    result = run_incident(LEVEL1 / "permissions", tmp_path, "none")
    assert result["masking_summary"]["secret"] >= 1


def test_invalid_packages_are_refused(out):
    package = json.loads((out / "misleading_change" / "package.json").read_text())
    for change in (
        {"decision": {"chosen": "APPROVE"}},
        {"extra": 1},
        {"summary": {**package["summary"], "one_line": ""}},
        {"hypotheses": [{**package["hypotheses"][0], "evidence_for": ["EV-LOG-9999"]}]},
        {"remediation": {**package["remediation"], "status": "APPLIED"}},
    ):
        with pytest.raises(ValidationError):
            Package.model_validate({**package, **change})


# --- the page


@pytest.mark.parametrize("name", NAMES)
def test_page_shows_the_essentials(tmp_path, name):
    result = run_incident(LEVEL1 / name, tmp_path, "none")
    html = (tmp_path / name / "report.html").read_text()
    shown = Page(html)
    for text in (
        "NOT APPLIED",
        result["summary"]["one_line"],
        result["summary"]["severity_justification"][1:],
        result["diagnosis"]["confidence"],
        result["remediation"]["stop_the_leak"]["change_summary"],
        "Approve",
        "Reject",
        "Investigate more",
        f"greengap decide {name} APPROVE",
        *(e["id"] for e in result["evidence"]),
    ):
        assert text in shown.text, text
    local = [link[1:] for link in shown.links if link.startswith("#")]
    assert local and set(local) <= set(shown.ids) and len(shown.ids) == len(set(shown.ids))
    assert not [
        t for t, _ in shown.tags if t in ("script", "iframe", "img", "form", "link", "object")
    ] and "http" not in re.sub(r"<pre>.*?</pre>", "", html, flags=re.S)


def poison(node):
    skip = {
        "id",
        "evidence",
        "evidence_for",
        "evidence_against",
        "verdict",
        "status",
        "confidence",
        "recommended_decision",
        "type",
        "mode",
        "decided_by",
        "schema_version",
        "location",
        "timing",
        "size",
        "options",
        "incident_id",
    }
    if isinstance(node, dict):
        return {k: v if k in skip and not isinstance(v, dict) else poison(v) for k, v in node.items()}
    if isinstance(node, list):
        return [poison(v) for v in node]
    return EVIL if isinstance(node, str) else node


def test_hostile_text_stays_text(out):
    folder = out / "misleading_change"
    package = json.loads((folder / "package.json").read_text())
    package = {
        **poison({k: v for k, v in package.items() if k != "evidence"}),
        "evidence": [{**e, "excerpt_masked": EVIL, "path": EVIL} for e in package["evidence"]],
        "security_flags": [{"source": EVIL, "line": 1, "pattern": EVIL, "text": EVIL}],
    }
    (folder / "package.json").write_text(json.dumps(package))
    html = render(out, folder)
    shown = Page(html)
    assert not [t for t, a in shown.tags if t in ("script", "img") or any(k.startswith("on") for k in a)]
    assert (
        "\u202e" not in html
        and "[U+202E]" in html
        and "{{ 7*7 }}" in shown.text
        and "49" not in re.findall(r"\{\{.*?\}\}", shown.text)
    )


@pytest.mark.parametrize(
    "n_in,n_out,logged,anomalous,unexplained,kinds",
    [
        (1000, 700, {"filtered": 100, "late": 200}, {"late": 200}, 0, ["total", "normal", "bad", "bad", "total"]),
        (1000, 1200, {}, {}, -200, ["total", "bad", "total"]),
        (0, 0, {}, {}, 0, ["total", "bad", "total"]),
        (1000, 0, {}, {}, 1000, ["total", "bad", "total"]),
        (100, 100, {"rejected": 500}, {"rejected": 500}, -500, ["total", "bad", "bad", "total"]),
    ],
)
def test_waterfall_stays_inside_the_chart(n_in, n_out, logged, anomalous, unexplained, kinds):
    hop = {
        "name": "x",
        "n_in": n_in,
        "n_out": n_out,
        "logged": logged,
        "anomalous": anomalous,
        "unexplained": unexplained,
        "runs_abnormal": 1,
        "runs_checked": 1,
    }
    rows = waterfall({"hops": [hop], "first_divergent_hop": "x"})["rows"]
    assert [r["kind"] for r in rows] == kinds
    assert all(0 <= r["start"] and r["start"] + r["width"] <= 100.001 for r in rows) and rows[-1]["value"] == n_out


def test_pages_without_counts_or_changes(make, tmp_path):
    make(logs={"x.log": "2026-03-02T20:05:00Z ERROR x broke\n"})
    run_incident(make.root, tmp_path / "o", "none")
    text = page(tmp_path / "o" / "T", tmp_path / "o").text
    assert "holds no record counts" in text and "lists no changes" in text


# --- decisions


def test_decision_is_recorded_and_shown(out, capsys):
    seal = decisions.fingerprint(out / "misleading_change")
    args = ["decide", "misleading_change", "APPROVE", "--by", " Asha\n Rao ", "--out", str(out), "--package", seal[:12]]
    before = (out / "misleading_change" / "package.json").read_bytes()
    assert (
        cli.main([*args, "--comment", "ok, password=Hunter2Secret!"]) == 0
        and "No fix was applied" in capsys.readouterr().out
    )
    saved = json.loads((out / "decisions" / "misleading_change.json").read_text())
    assert (
        saved["decision"],
        saved["decided_by"],
        saved["package_sha256"],
        saved["fix_applied"],
        saved["earlier_decisions"],
    ) == ("APPROVE", "Asha Rao", seal, False, [])
    assert (
        saved["decided_at"]
        and "Hunter2" not in saved["comment"]
        and (out / "misleading_change" / "package.json").read_bytes() == before
    )
    assert "Decided: Approve, by Asha Rao" in Page((out / "misleading_change" / "report.html").read_text()).text


def test_new_decision_keeps_the_old_one(out):
    for choice in ("APPROVE", "REJECT", "REQUEST_MORE_INVESTIGATION"):
        decisions.record(out, "misleading_change", choice, "A")
    saved = decisions.load(out, "misleading_change")
    assert saved["decision"] == "REQUEST_MORE_INVESTIGATION" and [
        d["decision"] for d in saved["earlier_decisions"]
    ] == ["APPROVE", "REJECT"]


def test_decision_does_not_carry_over_to_a_new_package(out):
    decisions.record(out, "misleading_change", "APPROVE", "A")
    package = out / "misleading_change" / "package.json"
    package.write_text(package.read_text().replace('"generated_at": "2', '"generated_at": "3'))
    write_report(out, package.parent)
    assert "newer than the last decision" in Page((package.parent / "report.html").read_text()).text


@pytest.mark.parametrize(
    "change",
    [
        {"decision": "YES"},
        {"by": " \n"},
        {"by": "x" * 101},
        {"comment": "x" * 2001},
        {"seen": "0" * 12},
        {"seen": ""},
        {"incident_id": "../x"},
        {"incident_id": "nope"},
        {"incident_id": ""},
    ],
)
def test_bad_decisions_are_refused(out, change):
    with pytest.raises(decisions.DecisionError):
        decisions.record(**{"out": out, "incident_id": "misleading_change", "decision": "APPROVE", "by": "A", **change})
    assert not (out / "decisions").exists()


def test_unreadable_decision_is_not_overwritten(out):
    (out / "decisions").mkdir()
    (out / "decisions" / "misleading_change.json").write_text("{broken")
    with pytest.raises(decisions.DecisionError, match="cannot be read"):
        decisions.record(out, "misleading_change", "APPROVE", "A")


def test_a_run_cannot_decide():
    root = Path(cli.__file__).parent
    callers = {p.name for p in root.rglob("*.py") if re.search(r"decisions\.record|import record", p.read_text())}
    assert callers == {"cli.py", "server.py"}


# --- the server


@pytest.fixture
def site(out):
    server = make_server(out, 0)
    threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    with httpx.Client(base_url=f"http://127.0.0.1:{server.server_port}") as client:
        yield client
    server.shutdown()
    server.server_close()


def form(site, **changes):
    fields = {
        a["name"]: a.get("value", "")
        for t, a in Page(site.get("/incident/misleading_change/").text).tags
        if t == "input"
    }
    return {**fields, "by": "Asha", "decision": "REJECT", **changes}


POST = "/incident/misleading_change/decision"


def test_button_records_a_decision(site, out):
    assert "misleading_change" in site.get("/").text and "waiting for a person" in site.get("/").text
    reply = site.post(POST, data=form(site, comment="not yet"))
    assert (
        reply.status_code == 303
        and "Decided: Reject" in Page(site.get(reply.headers["location"]).text).text
        and "<b>Reject</b>" in site.get("/").text
    )
    assert decisions.load(out, "misleading_change")["comment"] == "not yet"
    assert "Decided: Reject" in Page((out / "misleading_change" / "report.html").read_text()).text


def row(name, real=True, cause=True, confidence="High", flags=0, decision=None):
    return {
        "id": name,
        "summary": {"is_real_incident": real},
        "cause": cause,
        "confidence": confidence,
        "flags": flags,
        "decision": decision,
    }


def test_list_groups_every_incident_once_and_picks_examples():
    rows = [
        row("a"),
        row("b", cause=False, confidence="Low"),
        row("c", real=False, cause=False),
        row("d", real=None, cause=False),
        row("e", flags=2),
    ]
    assert [(g["id"], [r["id"] for r in g["rows"]]) for g in groups(rows)] == [
        ("named", ["a", "e"]),
        ("open", ["b", "d"]),
        ("alarms", ["c"]),
    ]
    assert [p["id"] for p in picks(rows)] == ["a", "b", "e", "c"] and groups([]) == picks([]) == []


def test_next_incident_skips_decided_ones():
    rows = [row("a"), row("b", decision="APPROVE"), row("c")]
    assert [following(rows, i) for i in "abc"] == ["c", "c", "a"] and following([row("a")], "a") is None


def test_menu_links_reach_a_section(site, out):
    for text in (
        site.get("/").text,
        site.get("/incident/misleading_change/").text,
        (out / "misleading_change" / "report.html").read_text(),
    ):
        tags = Page(text).tags
        assert {a["href"][1:] for _, a in tags if a.get("href", "").startswith("#")} <= {
            a["id"] for _, a in tags if "id" in a
        }
    assert (
        'href="/"' in site.get("/incident/misleading_change/").text and 'href="/"' not in text
    )  # a saved file has no server to go back to


@pytest.mark.parametrize(
    "fields,headers,status",
    [
        ({"token": "x"}, {}, 403),
        ({"token": "é"}, {}, 403),
        ({}, {"Origin": "http://evil.example"}, 403),
        ({}, {"Host": "evil.example"}, 403),
        ({"package": "0" * 64}, {}, 400),
        ({"package": ""}, {}, 400),
        ({"by": ""}, {}, 400),
        ({"decision": ""}, {}, 400),
        ({"comment": "x" * 30000}, {}, 413),
    ],
)
def test_forged_or_incomplete_posts_record_nothing(site, out, fields, headers, status):
    assert (
        site.post(POST, data=form(site, **fields), headers=headers).status_code == status
        and not (out / "decisions").exists()
    )


@pytest.mark.parametrize("length", ["\u00b2", "9" * 5000])  # isdigit() accepts the first, int() refuses both
def test_a_length_that_is_not_a_number_gets_an_answer(site, length):
    connection = http.client.HTTPConnection("127.0.0.1", site.base_url.port, timeout=5)
    connection.request("POST", POST, headers={"Content-Length": length})
    assert connection.getresponse().status == 413
    connection.close()


@pytest.mark.parametrize(
    "path",
    [
        "/incident/..%2f..%2fx/",
        "/incident/decisions/",
        "/incident/misleading_change/..%2f",
        "/incident/misleading_change/secret.txt",
        "/x",
        "/incident/%2e%2e/package.json",
    ],
)
def test_server_shows_nothing_else(site, out, path):
    (out / "misleading_change" / "secret.txt").write_text("TOP-SECRET")
    reply = site.get(path)
    assert reply.status_code in (400, 404) and "TOP-SECRET" not in reply.text


def test_server_files_and_headers(site):
    assert site.get("/incident/misleading_change/package.json").json()["incident_id"] == "misleading_change"
    reply = site.get("/incident/misleading_change/")
    assert (
        "default-src 'none'" in reply.headers["content-security-policy"]
        and site.get("/", headers={"Host": "evil.example"}).status_code == 403
    )


def test_enter_key_does_not_approve(site):
    buttons = [a for t, a in Page(site.get("/incident/misleading_change/").text).tags if t == "button"]
    assert "disabled" in buttons[0] and [b.get("value") for b in buttons[1:]] == list(
        decisions.OPTIONS
    )  # browsers use the first button for Enter


def test_low_confidence_is_not_presented_as_fact(make, tmp_path):
    make(
        runs=[make.run("clean", h, 1000, 1000) for h in range(10, 20)] + [make.run("clean", 20, 1000, 800)],
        changes=[{"id": "C1", "ts": make.hour(19), "type": "commit", "component": "clean", "summary": "tidy up"}],
    )
    result = run_incident(make.root, tmp_path / "o", "none")
    assert result["diagnosis"]["confidence"] == "Low" and " Cause: " not in result["summary"]["one_line"]


def test_every_saved_package_still_opens():
    """The README and the demo open runs that an older version wrote."""
    saved = [p.parent for p in (Path(__file__).parent.parent / "out").glob("*/*/package.json")]
    saved = [p for p in saved if p.parent.name != "live"]
    assert len(saved) > 100
    for folder in saved:
        assert "NOT APPLIED" in render(folder.parent, folder, token="t")
