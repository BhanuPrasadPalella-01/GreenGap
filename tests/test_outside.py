"""Causes that no change of ours explains, and incidents that only look like one."""

import pytest

from greengap.agent import rules
from greengap.config import settings
from greengap.extractors.common import parse_ts

LINEAGE = [["feed", "fetch"], ["fetch", "raw"], ["raw", "check"], ["check", "good"], ["good", "publish"]]


def steps(make, h, lost, category, n=1000):
    return [
        make.run("fetch", h, n, n, "feed", "raw"),
        make.run("check", h, n, n - lost, "raw", "good", **{category: lost}),
        make.run("publish", h, n - lost, n - lost, "good", "board"),
    ]


def history(make, category="rejected", lost=300):
    return [r for h in range(10, 20) for r in steps(make, h, 3, category)] + steps(make, 20, lost, category)


def cause(cards, verdict):
    return rules.diagnose(cards, verdict, settings()).root_cause


def breakdown(make, east, west, north, category="rejected"):
    lines = [f"{make.hour(h)} check {category}=3 by_plant={{east=1, west=1, north=1}}" for h in range(10, 20)]
    lines.append(
        f"{make.hour(20)} check {category}={east + west + north} by_plant={{east={east}, west={west}, north={north}}}"
    )
    return {"check.log": "\n".join(lines), "fetch.log": f"{make.hour(20)} fetch plant=east rows=400"}


@pytest.mark.parametrize("split,found", [((298, 1, 1), True), ((100, 100, 100), False)])
def test_loss_from_one_source_is_a_cause_outside(make, split, found):
    cards, verdict = make(history(make), logs=breakdown(make, *split), lineage=LINEAGE)
    named = cause(cards, verdict)
    assert bool(named) is found
    if found:
        assert (named.component, named.change_id) == ("check", None) and "east" in named.mechanism


def test_a_reason_is_not_a_source(make):
    logs = breakdown(make, 298, 1, 1) | {"fetch.log": "nothing else uses that name"}
    cards, verdict = make(history(make), logs=logs, lineage=LINEAGE)
    assert cause(cards, verdict) is None


def test_a_change_that_names_the_source_keeps_the_question_open(make):
    change = {"id": "C", "ts": make.hour(19), "type": "commit", "component": "fetch", "summary": "New reader for east"}
    cards, verdict = make(history(make), [change], breakdown(make, 298, 1, 1), lineage=LINEAGE)
    assert cards.outside is None


@pytest.mark.parametrize("where,found", [("fetch", True), ("check", False)])
def test_refusals_upstream_explain_a_loss_below(make, where, found):
    """A change below the refused call cannot cause the refusal. A change at the call can."""
    logs = {"fetch.log": f"{make.hour(20)} fetch HTTP 429 Too Many Requests"}
    component = "check" if where == "fetch" else "fetch"
    change = {"id": "C", "ts": make.hour(19), "type": "deploy", "component": component, "summary": "new build"}
    cards, verdict = make(history(make, "filtered"), [change], logs, lineage=LINEAGE)
    named = cause(cards, verdict)
    assert (named.component if named else None) == ("fetch" if found else None)


@pytest.mark.parametrize(
    "line,linked", [("and a.day between b.start_day and b.end_day", True), ("-- a comment", False)]
)
def test_a_removed_join_condition_explains_extra_rows(make, line, linked):
    runs = [make.run("price", h, 1000, 1000) for h in range(10, 20)] + [make.run("price", 20, 1000, 1800)]
    diff = f"--- a/price.sql\n+++ b/price.sql\n@@ -1,3 +1,2 @@\n from a join b\n   on a.id = b.id\n-{line}\n"
    change = {"id": "C", "ts": make.hour(19), "type": "commit", "component": "price", "summary": "tidy up"}
    cards, _ = make(runs, [{**change, "diff_path": "repo_snapshot/c.diff"}], files={"repo_snapshot/c.diff": diff})
    assert bool(cards.changes[0]["link"]) is linked


@pytest.mark.parametrize("bucket,location", [("in-box-7", "yes"), ("other-box-9", "unknown")])
def test_a_change_to_a_resource_that_the_step_uses(make, bucket, location):
    runs = [make.run("fetch", h, 1000, 1000) for h in range(10, 20)] + [make.run("fetch", 20, 100, 100)]
    diff = "--- a/s.tf\n+++ b/s.tf\n@@ -1,1 +1,1 @@\n-  age = 30\n+  age = 2\n"
    change = {"id": "C", "ts": make.hour(19), "type": "infra", "component": bucket, "summary": "housekeeping"}
    cards, verdict = make(
        runs,
        [{**change, "diff_path": "repo_snapshot/c.diff"}],
        {"fetch.log": f"{make.hour(20)} fetch read gs://in-box-7/today.csv"},
        {"repo_snapshot/c.diff": diff},
    )
    assert cards.changes[0]["fit"]["location"] == location
    assert bool(cause(cards, verdict)) is (location == "yes")


def test_a_slow_schedule_does_not_make_a_change_too_old(make):
    """Nothing ran between the last healthy run and the onset, so the change is as recent as it can be."""
    runs = [make.run("fetch", h, 1000, 1000) for h in (0, 1, 2, 3)] + [make.run("fetch", 60, 1000, 600)]
    change = {"id": "C", "ts": make.hour(20), "type": "commit", "component": "fetch", "summary": "tidy up"}
    cards, _ = make(runs, [change], window=(59, 62))
    assert cards.changes[0]["fit"]["timing"] == "yes"


def test_a_tiny_loss_upstream_is_not_the_first_fault(make):
    runs = [r for h in range(10, 20) for r in steps(make, h, 0, "rejected")] + [
        make.run("fetch", 20, 1000, 995, "feed", "raw"),
        make.run("check", 20, 995, 400, "raw", "good"),
    ]
    cards, _ = make(runs, lineage=LINEAGE)
    assert cards.ledger.first_divergent == "check"


@pytest.mark.parametrize("n,status", [("about 800 parcels", "false_alarm"), ("about 90 parcels", "real_incident")])
def test_an_approved_amount_explains_extra_volume(make, n, status):
    runs = [make.run("fetch", h, 1000, 1000) for h in range(10, 20)] + [make.run("fetch", 20, 1800, 1800)]
    text = f"# Late upload\nApproved on 2026-03-02.\nThe depot sends {n} tonight.\n"
    assert make(runs, files={"tickets/T-1.md": text})[1]["status"] == status


@pytest.mark.parametrize("closed,status", [("four of five sites", "false_alarm"), ("none", "real_incident")])
def test_opening_hours_explain_a_quiet_day(make, closed, status):
    runs = [make.run("fetch", h, 1000, 1000) for h in range(10, 20)] + [make.run("fetch", 20, 200, 200)]
    table = f"# Opening hours, March\n\n| Date | Closed |\n|---|---|\n| Mon 2 | {closed} |\n| Tue 3 | all |\n"
    assert make(runs, files={"tickets/opening-hours.md": table})[1]["status"] == status


def test_a_memory_error_points_to_the_edited_limit(make):
    """Small runs finished after the change, so its timing alone proves nothing. The error names the setting."""
    runs = [make.run("fetch", h, 1000, 1000) for h in range(10, 20)] + [make.run("fetch", 20, 5000, 0, status="FAILED")]
    diff = "--- a/f.yaml\n+++ b/f.yaml\n@@ -1,1 +1,1 @@\n-memory: 6Gi\n+memory: 2Gi\n"
    change = {"id": "C", "ts": make.hour(15), "type": "infra", "component": "fetch", "summary": "tidy up"}
    logs = {"fetch.log": f"{make.hour(20)} fetch err: terminated: reason=OOMKilled"}
    cards, verdict = make(runs, [{**change, "diff_path": "repo_snapshot/c.diff"}], logs, {"repo_snapshot/c.diff": diff})
    assert cards.changes[0]["fit"]["timing"] == "unknown" and cause(cards, verdict).change_id == "C"


@pytest.mark.parametrize(
    "error,word",
    [
        ("LockTimeoutException: table is held by run 19", "left behind"),
        ("TLS handshake failed: certificate has expired", "expired"),
        ("x509: certificate has expired or is not yet valid", "expired"),
        ("clock skew of 340 s against the server", "clock"),
        ("something odd happened", None),
    ],
)
def test_errors_that_name_their_own_cause(make, error, word):
    runs = [make.run("fetch", h, 1000, 1000) for h in range(10, 20)] + [make.run("fetch", 20, 1000, 0, status="FAILED")]
    logs = {"fetch.log": f"{make.hour(20)} ERROR fetch {error}"}
    cards, verdict = make(runs, logs=logs)
    named = cause(cards, verdict)
    assert (named.component, word in named.mechanism) == ("fetch", True) if word else named is None


def test_a_night_is_no_baseline_for_a_morning(make):
    day = {h: 5000 if 8 <= h % 24 <= 11 else 1000 for h in range(0, 48)}
    runs = [make.run("fetch", h, day[h], day[h]) for h in range(0, 36)]
    cards, _ = make(runs, window=(32, 36))
    assert not cards.ledger.hop("fetch").volume["unusual"]
    make.root.rename(make.root.with_name("before"))
    fewer = [r if i < 32 else make.run("fetch", i, 3000, 3000) for i, r in enumerate(runs)]
    assert make(fewer, window=(32, 36))[1]["status"] == "real_incident"


def test_two_separate_faults_are_both_named(make):
    runs = [r for h in range(10, 20) for r in steps(make, h, 3, "rejected")] + [
        make.run("fetch", 20, 1000, 1000, "feed", "raw"),
        make.run("check", 20, 1000, 700, "raw", "good", rejected=300),
        make.run("publish", 20, 700, 500, "good", "board", filtered=200),
    ]
    changes = [
        {"id": "A", "ts": make.hour(19), "type": "commit", "component": "check", "summary": "stricter validation"},
        {"id": "B", "ts": make.hour(19), "type": "commit", "component": "publish", "summary": "new filter"},
    ]
    cards, verdict = make(runs, changes, lineage=LINEAGE)
    assert cause(cards, verdict).change_id == "A"
    assert [(o["component"], o["change_id"]) for o in cards.others] == [("publish", "B")]


@pytest.mark.parametrize(
    "text", ["11/02/2026 06:10:03 UTC x", "11.02.2026 06:10:03 x", "W0211 06:10:03.6 main.go:8] a/2025-01-01"]
)
def test_timestamps_at_the_start_of_a_line(text):
    near = parse_ts("2026-02-11T09:00:00Z")
    assert parse_ts(text, near) == parse_ts("2026-02-11T06:10:03Z")


def test_balanced_counts_do_not_answer_a_complaint_about_values(make):
    runs = [make.run("fetch", h, 1000, 1000) for h in range(10, 21)]
    signal = {"type": "complaint", "source": "desk", "message": "the promised day is wrong", "ts": make.hour(22)}
    assert make(runs, manifest={"signal": signal})[1]["status"] == "insufficient_evidence"


def test_a_usual_rate_is_not_the_start_of_the_fault(make):
    """The code does not declare the filter. The run before the change still filtered no more than it always does."""
    lost = {h: 3 for h in range(8, 21)} | {21: 700}
    runs = [make.run("fetch", h, 1000, 1000 - n, filtered=n) for h, n in lost.items()]
    cards, _ = make(runs, files={"repo_snapshot/fetch.py": "rows = read()"}, window=(20, 22))
    assert cards.fault["onset"] == parse_ts(make.hour(21))


def test_a_lookup_table_is_not_counted_as_records(make):
    def join(h, n, out):
        inputs = [{"dataset": "scans", "rowCount": n}, {"dataset": "zones", "rowCount": 500}]
        return {**make.run("fetch", h, n, out), "inputs": inputs}

    runs = [join(h, 1000 + 10 * h, 1000 + 10 * h) for h in range(10, 20)]
    assert make([*runs, join(20, 1200, 1200)])[0].ledger.hop("fetch").status == "balanced"
    make.root.rename(make.root.with_name("before"))
    hop = make([*runs, join(20, 1200, 900)])[0].ledger.hop("fetch")
    assert (hop.status, hop.missing) == ("unlogged_leak", 300)


def test_a_refusing_service_outranks_a_change_that_a_healthy_run_followed(make):
    rows = [f"{make.hour(h)},fetch,vendor_429_ratio,0" for h in range(8, 20)]
    metrics = "ts,component,metric,value\n" + "\n".join([*rows, f"{make.hour(20)},fetch,vendor_429_ratio,0.9"])
    change = {"id": "C", "ts": make.hour(14), "type": "commit", "component": "check", "summary": "rejected: new name"}
    cards, verdict = make(history(make), [change], lineage=LINEAGE, files={"metrics.csv": metrics})
    named = cause(cards, verdict)
    assert (named.component, named.change_id) == ("fetch", None)


@pytest.mark.parametrize("line", ["Dec 31 23:50:00 host fetch", "E1231 23:50:00.1 main.go:3] x"])
def test_a_line_from_december_fits_an_incident_in_january(line):
    assert parse_ts(line, parse_ts("2026-01-02T00:00:00Z")) == parse_ts("2025-12-31T23:50:00Z")
