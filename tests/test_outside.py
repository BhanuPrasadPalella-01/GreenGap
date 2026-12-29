"""Causes that no change of ours explains, and incidents that only look like one."""

import pytest

from greengap.agent import rules
from greengap.config import settings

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


def test_balanced_counts_do_not_answer_a_complaint_about_values(make):
    runs = [make.run("fetch", h, 1000, 1000) for h in range(10, 21)]
    signal = {"type": "complaint", "source": "desk", "message": "the promised day is wrong", "ts": make.hour(22)}
    assert make(runs, manifest={"signal": signal})[1]["status"] == "insufficient_evidence"
