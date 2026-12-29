import pathlib

import pytest

from greengap.bundle.loader import load
from greengap.config import settings
from greengap.extractors.cards import build_cards
from greengap.extractors.lineage import Graph
from greengap.playbook import playbooks
from greengap.triage import triage

LEVEL1 = pathlib.Path(__file__).parent / "fixtures" / "level1"


@pytest.mark.parametrize(
    "name,status,domain",
    [
        ("missing_records", "real_incident", "schema_contract_change"),
        ("misleading_change", "real_incident", "data_quality_source_condition"),
        ("permissions", "real_incident", "auth_permissions_connectivity"),
        ("false_alarm", "false_alarm", "none"),
    ],
)
def test_level1_triage(name, status, domain):
    result = triage(build_cards(load(LEVEL1 / name)), settings())
    assert (result["status"], result["domain"]) == (status, domain)


def test_every_sign_cites_stored_evidence(make):
    cards, result = make(
        [make.run("clean", 20, 1000, 800)],
        alerts=[{"id": "A", "ts": make.hour(21), "component": "clean", "message": "gap"}],
    )
    cited = [i for s in result["real_signs"] + result["false_alarm_signs"] for i in s["evidence"]]
    assert cited and all(cards.store.get(i) for i in cited)
    assert all(cards.store.get(i) for i in cards.ids.values())


def test_all_nine_playbooks_and_the_fallback_exist():
    assert len(playbooks()) == 10 and "unclassified" in playbooks()


def test_unseen_problem_is_unclassified(make):
    cards, result = make([make.run("clean", 20, 1000, 800)])
    assert result["status"] == "real_incident" and result["domain"] == "unclassified"


def test_severity_quotes_its_numbers(make):
    manifest = {
        "business": {"unit": "parcel_scans", "sla": {"completeness_pct": 99}, "criticality": {"publish": "high"}}
    }
    cards, result = make(
        [make.run("clean", h, 20000, 20000) for h in range(10, 20)] + [make.run("clean", 20, 20000, 8000)],
        manifest=manifest,
        lineage=[["clean", "enrich"], ["enrich", "publish"]],
    )
    text = result["severity_justification"]
    assert result["severity"] == "SEV1"
    for part in (
        "12000 parcel scans",
        "60.0% of input",
        "completeness is 40.00%, target 99%",
        "3 downstream component(s)",
        "publish=high",
    ):
        assert part in text


def test_calendar_event_must_fit_the_size_of_the_drop(make):
    runs = [make.run("clean", h, 1000, 1000) for h in range(10, 20)] + [make.run("clean", 20, 50, 50)]
    manifest = {"signal": {"message": "volume 95% below normal", "ts": make.hour(22)}}
    _, result = make(
        runs,
        manifest=manifest,
        files={"ops_calendar.txt": "2026-03-02 regional holiday, expected volume 40-60% of normal\n"},
    )
    assert result["status"] == "real_incident" and any("does not explain" in n for n in result["notes"])


def test_errors_are_clustered_and_known_noise_is_marked(make):
    old = "".join(f"2026-03-02T{h:02d}:00:01Z ERROR clean cache miss for key {h * 97}\n" for h in range(10, 22))
    new = "".join(f"2026-03-02T20:0{m}:00Z ERROR clean lookup failed for id {m * 1231}\n" for m in range(1, 9))
    cards, _ = make(
        logs={"clean.log": old + new + "2026-03-02T20:30:00Z INFO clean done, 0 errors, no failures\n"},
        lineage=[["a", "clean"]],
    )
    assert [(e["count"], e["new"]) for e in cards.errors] == [(8, True), (2, False)]


def test_error_that_was_retried_without_loss_is_not_an_incident(make):
    runs = [make.run("clean", h, 1000, 1000) for h in range(10, 21)]
    _, result = make(runs, logs={"clean.log": "2026-03-02T20:01:00Z ERROR clean connection reset, retrying\n"})
    assert result["status"] == "false_alarm" and any("all records arrived" in n for n in result["notes"])


def test_alerts_are_grouped_by_lineage_and_time(make):
    def alert(i, component, minute, message="late"):
        return {
            "id": i,
            "ts": f"2026-03-02T20:{minute:02d}:00Z",
            "component": component,
            "name": "n",
            "message": message,
        }

    cards, _ = make(
        alerts=[
            alert("1", "clean", 0),
            alert("2", "publish", 5),
            alert("3", "publish", 9),
            alert("4", "island", 6),
            alert("5", "clean", 55, "recovered"),
        ],
        lineage=[["clean", "publish"], ["island", "x"]],
    )
    groups = {tuple(g["alerts"]): g for g in cards.alerts}
    assert set(groups) == {("1", "2", "3"), ("4",), ("5",)}
    assert groups["1", "2", "3"]["duplicates"] == 1 and groups["1", "2", "3"]["most_upstream"] == "clean"


def test_metric_inside_its_band_supports_a_false_alarm(make):
    points = [(make.hour(h), "clean", "lag", 5 + h % 3) for h in range(8, 22)]
    _, result = make(
        metrics=points, alerts=[{"id": "A", "ts": make.hour(21), "component": "clean", "message": "lag high"}]
    )
    assert result["status"] == "false_alarm"


def test_missing_run_is_an_incident(make):
    _, result = make([make.run("clean", h, 1000, 1000) for h in range(10, 18)])
    assert result["status"] == "real_incident" and "normally starts every 60 minutes" in result["real_signs"][0]["text"]


def test_similar_past_incident_is_listed(make):
    past = [
        {"id": "P1", "summary": "ZEBRA feed sent bad codes, cleaned by loader-7"},
        {"id": "P2", "summary": "unrelated"},
    ]
    cards, _ = make(logs={"x.log": "2026-03-02T20:00:00Z ERROR bad codes from ZEBRA\n"}, past=past)
    assert [p["id"] for p in cards.past] == ["P1"]


def test_graph_survives_cycles():
    g = Graph([("a", "b"), ("b", "c"), ("c", "a"), ("c", "d")])
    assert set(g.order) == set("abcd") and set(g.upstream("d")) == set("abc") and g.downstream("a") == ["b", "c", "d"]
