import pathlib
import time

import pytest

from greengap.bundle.loader import load
from greengap.extractors.cards import build_cards

LEVEL1 = pathlib.Path(__file__).parent / "fixtures" / "level1"


def history(make, job="clean", n=10, **extra):
    return [make.run(job, h, 1000, 1000 - sum(extra.values()), **extra) for h in range(10, 10 + n)]


# --- the Level 1 samples


def test_level1_missing_records():
    ledger = build_cards(load(LEVEL1 / "missing_records")).ledger
    hop = ledger.first
    assert (hop.name, hop.status, hop.n_in, hop.n_out, hop.logged, hop.missing, hop.unexplained) == (
        "load",
        "logged_loss",
        10000,
        9350,
        {"rejected": 650},
        650,
        0,
    )
    assert ledger.unexplained_pct() == 0


def test_level1_misleading_change():
    cards = build_cards(load(LEVEL1 / "misleading_change"))
    assert (cards.ledger.first.name, cards.ledger.first.logged) == ("window", {"late": 400})
    assert cards.ledger.hop("transform").logged == {"filtered": 0}
    by_summary = {c["summary"].split()[0]: c["verdict"] for c in cards.changes}
    assert by_summary == {"transform": "cleared", "hub": "prime_suspect"}


def test_level1_false_alarm():
    ledger = build_cards(load(LEVEL1 / "false_alarm")).ledger
    assert ledger.status == "balanced" and {h.status for h in ledger.hops} == {"balanced"}
    assert all(h.n_in == h.n_out == 3000 for h in ledger.hops)


# --- edge cases


def test_unlogged_leak(make):
    cards, result = make(history(make) + [make.run("clean", 20, 1000, 870)])
    hop = cards.ledger.first
    assert (hop.status, hop.unexplained, hop.missing) == ("unlogged_leak", 130, 130)
    assert cards.ledger.unexplained_pct() == 100 and result["status"] == "real_incident"


def test_logged_and_unlogged_loss_are_both_reported(make):
    cards, _ = make(history(make) + [make.run("clean", 20, 1000, 700, rejected=200)])
    hop = cards.ledger.first
    assert (
        hop.statuses == ["unlogged_leak", "logged_loss"]
        and hop.anomalous == {"rejected": 200}
        and hop.unexplained == 100
    )
    assert cards.ledger.abnormal_total == 300 and cards.ledger.unexplained_pct() == 33.33
    assert cards.ledger.unexplained_pct(attributed=90) == 3.33


def test_duplicates_are_excess(make):
    cards, _ = make(history(make) + [make.run("clean", 20, 1000, 1200)])
    assert (cards.ledger.first.status, cards.ledger.first.unexplained) == ("excess", -200)


def test_dedup_that_stops_removing_is_excess_even_though_in_equals_out(make):
    cards, _ = make(history(make, dedup_removed=50) + [make.run("clean", 20, 1000, 1000, dedup_removed=0)])
    hop = cards.ledger.first
    assert hop.status == "excess" and hop.not_removed == {"dedup_removed": 50} and hop.unexplained == 0


def test_filter_inside_its_baseline_is_legitimate(make):
    cards, result = make(
        history(make, filtered=80) + [make.run("clean", 20, 1000, 918, filtered=82)],
        files={"repo_snapshot/clean.sql": "-- clean\nselect * from a where test = false\n"},
    )
    assert cards.ledger.status == "balanced" and cards.ledger.hops[0].legitimate == {"filtered": 82}
    assert result["status"] == "false_alarm"


def test_filter_outside_its_baseline_is_a_suspect(make):
    cards, _ = make(history(make, filtered=80) + [make.run("clean", 20, 1000, 700, filtered=300)])
    assert cards.ledger.first.anomalous == {"filtered": 300} and cards.ledger.first.status == "logged_loss"


def test_undeclared_filter_is_not_legitimate_when_we_have_the_code(make):
    cards, _ = make(
        history(make, filtered=80) + [make.run("clean", 20, 1000, 920, filtered=80)],
        files={"repo_snapshot/clean.py": "def clean(rows):\n    return rows\n"},
    )
    assert cards.ledger.first.anomalous == {"filtered": 80}


def test_new_filter_touched_by_a_change_is_a_suspect_without_a_baseline(make):
    change = {"id": "C1", "ts": make.hour(19), "component": "clean", "summary": "tighten the filter"}
    cards, _ = make([make.run("clean", 20, 1000, 900, filtered=100)], [change])
    assert cards.ledger.first.anomalous == {"filtered": 100} and cards.changes[0]["verdict"] == "prime_suspect"


@pytest.mark.parametrize(
    "files,outcome",
    [
        (
            {"repo_snapshot/clean.yaml": "job: clean\nallowed_lateness: 10m\nlate_output: clean_late_dlq\n"},
            "recoverable",
        ),
        ({"logs/clean.log": "2026-03-02T20:05:00Z clean dropped late events beyond watermark\n"}, "dropped"),
        ({}, "unknown"),
    ],
)
def test_late_data(make, files, outcome):
    cards, _ = make(history(make) + [make.run("clean", 20, 1000, 900, late=100)], files=files)
    assert cards.ledger.first.anomalous == {"late": 100} and cards.freshness["lateness"]["outcome"] == outcome


def test_no_counts_anywhere(make):
    runs = [{"run_id": "1", "job": "clean", "status": "SUCCESS", "start": make.hour(20)}]
    cards, result = make(runs, logs={"clean.log": "2026-03-02T20:05:00Z clean started\n"})
    assert cards.ledger.status == "unavailable" and result["status"] == "insufficient_evidence"


def test_failed_job_with_zero_output(make):
    cards, result = make(history(make) + [make.run("clean", 20, 1000, 0, status="FAILED")])
    assert cards.ledger.status == "job_failed" and cards.ledger.first.status == "zero_output_job_failed"
    assert (
        cards.ledger.abnormal_total == 0 and cards.ledger.unexplained_pct() == 0 and result["status"] == "real_incident"
    )


def test_failed_job_whose_retry_worked_is_not_a_loss(make):
    cards, _ = make(
        history(make) + [make.run("clean", 20, 1000, 0, status="FAILED"), make.run("clean", 21, 1000, 1000)]
    )
    assert cards.ledger.status == "balanced" and "followed by a successful run" in " ".join(cards.ledger.hops[0].notes)


def test_partial_counts_are_unknown_and_never_filled_in(make):
    partial = make.run("enrich", 20, 1000, None, source="b", target="c")
    cards, _ = make(
        [make.run("clean", 20, 1000, 1000), partial, make.run("publish", 20, 990, 990, source="c", target="d")]
    )
    hop = cards.ledger.hop("enrich")
    assert (hop.status, hop.n_out, hop.missing, hop.unexplained) == ("unknown", None, None, None)
    assert cards.ledger.hop("clean").status == "balanced"


def test_first_divergent_hop_is_the_most_upstream_one(make):
    runs = [
        make.run("publish", 20, 900, 850, source="c", target="d"),
        make.run("clean", 20, 1000, 900, source="a", target="c"),
    ]
    assert make(runs)[0].ledger.first_divergent == "clean"


# --- cases that need more than in - logged loss - out, see docs/DECISIONS.md


def test_aggregation_is_compared_with_its_own_ratio(make):
    before = [make.run("rollup", h, 1000, 100) for h in range(10, 20)]
    assert make(before + [make.run("rollup", 20, 1000, 101)])[0].ledger.status == "balanced"


def test_aggregation_that_falls_below_its_ratio_is_a_leak(make):
    before = [make.run("rollup", h, 1000, 100) for h in range(10, 20)]
    assert make(before + [make.run("rollup", 20, 1000, 40)])[0].ledger.first.unexplained == 60


def test_aggregation_without_a_baseline_is_not_applicable(make):
    cards, _ = make(
        [make.run("rollup", 20, 1000, 100)],
        files={"repo_snapshot/rollup.sql": "-- rollup\nselect k, count(*) from a group by k\n"},
    )
    assert cards.ledger.hops[0].status == "not_applicable" and cards.ledger.first is None


def test_loss_between_two_jobs(make):
    runs = [make.run("clean", 20, 1000, 1000, target="b"), make.run("publish", 21, 940, 940, source="b", target="c")]
    hop = make(runs)[0].ledger.first
    assert (hop.kind, hop.unexplained, hop.between) == ("transfer", 60, ["clean", "publish"])


def test_leak_and_excess_do_not_cancel_out(make):
    runs = [make.run("clean", 20, 1000, 900, target="b"), make.run("publish", 20, 900, 1000, source="b", target="c")]
    ledger = make(runs)[0].ledger
    assert ledger.abnormal_total == 200 and ledger.unexplained_pct() == 100


def test_input_volume_drop_is_noticed_though_the_ledger_balances(make):
    cards, result = make(history(make) + [make.run("clean", 20, 100, 100)])
    assert cards.ledger.status == "balanced" and result["status"] == "real_incident"
    assert "100 records per run, baseline 1000" in result["real_signs"][0]["text"]


# --- counts from logs, in several styles


@pytest.mark.parametrize(
    "line",
    [
        "2026-03-02T20:05:00Z INFO [clean] rows_in=1000 rows_out=870 rejected=0",
        "2026-03-02 20:05:00 clean: received=1,000 written=870",
        '{"ts": "2026-03-02T20:05:00Z", "job": "clean", "recordsRead": 1000, "recordsWritten": 870}',
        "2026-03-02T20:05:00Z clean read 1000 rows and wrote 870 rows",
        "02/Mar/2026:20:05:00 stage=clean input=1000 output=870",
    ],
)
def test_log_styles(make, line):
    cards, _ = make(logs={"app.log": line + "\n"}, lineage=[["a", "clean"], ["clean", "b"]])
    assert cards.ledger.first and cards.ledger.first.name == "clean" and cards.ledger.first.unexplained == 130


def test_repeated_log_lines_are_separate_runs(make):
    text = "".join(f"2026-03-02T{h:02d}:05:00Z clean in=1000 out={1000 if h < 20 else 900}\n" for h in range(12, 22))
    hop = make(logs={"clean.log": text})[0].ledger.first
    assert (hop.runs_checked, hop.unexplained, hop.baseline["runs"]) == (2, 200, 8)


def test_a_few_more_rejects_than_usual_is_noise(make):
    runs = [
        make.run("clean", h, 500, 500 - n, rejected=n) for h, n in zip(range(10, 20), (1, 0, 2, 1, 1, 0, 3, 1, 2, 1))
    ]
    assert make(runs + [make.run("clean", 20, 500, 496, rejected=4)])[0].ledger.status == "balanced"


def test_rare_rejects_are_noise_but_first_ever_rejects_are_not(make):
    before = [
        make.run("clean", h, 500, 500 - n, rejected=n) for h, n in zip(range(10, 20), (0, 0, 1, 0, 0, 2, 0, 0, 0, 1))
    ]
    never = [make.run("other", h, 500, 500, source="x", target="y", rejected=0) for h in range(10, 20)]
    ledger = make(
        before
        + never
        + [
            make.run("clean", 20, 500, 498, rejected=2),
            make.run("other", 20, 500, 498, source="x", target="y", rejected=2),
        ]
    )[0].ledger
    assert ledger.hop("clean").status == "balanced" and ledger.hop("other").status == "logged_loss"


def test_large_log_is_processed_quickly(make):
    text = "".join(
        f"2026-03-02T{h:02d}:00:01Z {'ERROR' if i % 9 == 0 else 'INFO'} clean batch={i} in=10 out=10\n"
        for h in range(22)
        for i in range(450)
    )
    start = time.perf_counter()
    make(logs={"clean.log": text})
    assert time.perf_counter() - start < 10
