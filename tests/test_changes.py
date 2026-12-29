import pytest

LINEAGE = [["scan", "clean"], ["clean", "enrich"], ["enrich", "publish"], ["other", "report"]]


def leak(make, **extra):
    return [make.run("clean", h, 1000, 1000) for h in range(10, 20)] + [make.run("clean", 20, 1000, 800, **extra)]


def change(make, component, h=19, summary="tidy up", **extra):
    return {"id": "C", "ts": make.hour(h), "type": "commit", "component": component, "summary": summary, **extra}


@pytest.mark.parametrize(
    "component,h,location,timing,verdict",
    [
        ("clean", 19, "yes", "yes", "unknown"),  # size is still unknown
        ("scan", 19, "yes", "yes", "unknown"),
        ("enrich", 19, "no", "yes", "cleared"),  # downstream of the fault
        ("report", 19, "no", "yes", "cleared"),  # another branch
        ("clean", 21, "yes", "no", "cleared"),  # after the onset
        ("clean", 14, "yes", "unknown", "unknown"),  # healthy runs came after it
        ("unheard-of", 19, "unknown", "yes", "unknown"),
    ],
)
def test_location_and_timing(make, component, h, location, timing, verdict):
    cards, _ = make(leak(make), [change(make, component, h)], lineage=LINEAGE)
    found = cards.changes[0]
    assert (found["fit"]["location"], found["fit"]["timing"], found["verdict"]) == (location, timing, verdict)


def test_change_older_than_the_limit_is_not_cleared(make):
    cards, _ = make([make.run("clean", 50, 1000, 800)], [change(make, "clean", 0)], window=(50, 52))
    assert cards.changes[0]["fit"]["timing"] == "unknown" and cards.changes[0]["verdict"] == "unknown"


def test_logged_category_gives_the_size(make):
    cards, _ = make(leak(make, rejected=200), [change(make, "clean", summary="stricter schema validation")])
    assert cards.changes[0]["verdict"] == "prime_suspect" and cards.changes[0]["explained_records"] == 200


def test_two_causes_share_the_loss(make):
    logs = {
        "clean.log": (
            "2026-03-02T20:05:00Z WARN clean skipped 120 rows for carrier=ZEBRA\n2026-03-02T20:06:00Z WARN clean "
            "skipped 70 rows for carrier=LYNX\n"
        )
    }
    cards, _ = make(
        leak(make),
        [
            change(make, "clean", summary="onboard carrier ZEBRA"),
            {**change(make, "scan", summary="new codes for LYNX"), "id": "D"},
        ],
        logs,
        lineage=LINEAGE,
    )
    assert {c["id"]: (c["verdict"], c["explained_records"]) for c in cards.changes} == {
        "C": ("prime_suspect", 120),
        "D": ("prime_suspect", 70),
    }
    attributed = sum(c["explains_unlogged"] for c in cards.changes)
    assert cards.ledger.unexplained_pct(attributed) == 5.0


def test_size_alone_never_clears(make):
    logs = {"clean.log": "2026-03-02T20:05:00Z WARN clean skipped 3 rows for carrier=ZEBRA\n"}
    cards, _ = make(leak(make), [change(make, "clean", summary="onboard carrier ZEBRA")], logs)
    assert cards.changes[0]["fit"]["size"] == "no" and cards.changes[0]["verdict"] == "unknown"


def test_filter_that_removed_nothing_is_cleared(make):
    runs = [make.run("scan", 20, 1000, 1000, source="z", target="a", filtered=0), make.run("clean", 20, 1000, 800)]
    cards, _ = make(runs, [change(make, "scan", summary="new filter for test sites")])
    assert cards.changes[0]["fit"]["location"] == "yes" and cards.changes[0]["verdict"] == "cleared"


def test_dedup_change_is_not_cleared_when_dedup_stopped_working(make):
    runs = [make.run("clean", h, 1000, 950, dedup_removed=50) for h in range(10, 20)] + [
        make.run("clean", 20, 1000, 1000, dedup_removed=0)
    ]
    cards, _ = make(runs, [change(make, "clean", summary="change dedup key")])
    assert cards.changes[0]["verdict"] == "prime_suspect"


def test_fault_with_no_known_place_gives_location_unknown(make):
    cards, _ = make(changes=[change(make, "clean")])
    assert cards.changes[0]["fit"]["location"] == "unknown"


def test_changes_with_the_same_id_keep_their_own_evidence(make):
    cards, _ = make(
        leak(make), [change(make, "clean", summary="first"), change(make, "scan", summary="second")], lineage=LINEAGE
    )
    assert len({c["id"] for c in cards.changes}) == 2
    assert all(c["summary"] in cards.store.get(cards.ids["change", c["id"]]).excerpt_masked for c in cards.changes)


def diff(old, new):
    return {"repo_snapshot/c.diff": f"--- a/clean.sql\n+++ b/clean.sql\n@@ -1 +1 @@\n-{old}\n+{new}\n"}


@pytest.mark.parametrize(
    "old,new,summary,linked",
    [
        ("LEFT JOIN b", "JOIN b", "tidy up", True),
        ("-- the LEFT JOIN b", "-- the JOIN b", "tidy up", False),  # only a comment changed
        ("SELECT x", "SELECT x, y", "tidy up", False),
        (None, None, "correct a comment about the join and the filter", False),
    ],
)  # a mention is not an edit
def test_unlogged_loss_needs_an_edited_line(make, old, new, summary, linked):
    extra = {"diff_path": "repo_snapshot/c.diff"} if old else {}
    cards, _ = make(
        leak(make),
        [change(make, "clean", summary=summary, **extra)],
        files=diff(old, new) if old else {},
        lineage=LINEAGE,
    )
    found = cards.changes[0]
    assert bool(found["link"]) is linked and found["verdict"] == "unknown" and found["fit"]["size"] == "unknown"


def test_logs_without_counts_link_a_change_through_the_run_records(make):
    logs = {
        "clean.log": "".join(
            f"2026-03-02T20:0{i}:00Z WARN clean rows rejected: {name}\n"
            for i, name in enumerate(("field zone_ref is missing", "field zone_ref is missing", "bad value"))
        )
    }
    cards, _ = make(
        leak(make, rejected=200),
        [change(make, "scan", summary="rename zone_ref to zone_key")],
        logs=logs,
        lineage=LINEAGE,
    )
    assert cards.changes[0]["verdict"] == "prime_suspect" and "2 of 3 log lines" in cards.changes[0]["reason"]


@pytest.mark.parametrize(
    "text,kept",
    [
        ("AttributeError in geo-lib: 'Client' has no attribute 'write'", True),
        ("raised by geo-lib: 'x'", True),
        ("cannot reach geo-lib.internal:5432", True),
        ("geo-lib='x'", False),
        ("{geo-lib: 'x'}", False),
        ('"geo-lib": 5', False),
    ],
)
def test_names_of_things_are_told_apart_from_field_names(text, kept):
    from greengap.extractors.changes import FIELD_NAME

    assert ("geo-lib" in FIELD_NAME.sub(" ", text)) is kept
