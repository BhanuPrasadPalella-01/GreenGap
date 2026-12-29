"""Gaps that the fourth held-out set showed, each with the case that must not trigger it."""

import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from greengap.bundle.loader import load
from greengap.config import settings
from greengap.extractors.cards import build_cards
from greengap.extractors.changes import cosmetic
from greengap.extractors.errors import _level
from greengap.run import run_incident
from greengap.triage import triage

SET = Path(__file__).parent.parent / "heldout4"


@pytest.fixture
def look(tmp_path):
    def go(name, edit=lambda folder: None):
        folder = tmp_path / name
        shutil.copytree(SET / name, folder)
        edit(folder)
        cards = build_cards(load(folder))
        return cards, triage(cards, settings())

    return go


def swap(path, old, new):
    def edit(folder):
        for file in folder.glob(path):
            text = file.read_text()
            assert old in text
            file.write_text(text.replace(old, new))

    return edit


def test_an_outage_is_no_false_alarm_although_every_record_arrived(look):
    cards, verdict = look("BR-V6H1")
    assert verdict["status"] == "real_incident" and cards.outside["kind"] == "service"


def test_without_a_metric_of_the_service_the_change_is_not_ruled_out(look):
    cards, _ = look("BR-V6H1", lambda f: (f / "metrics.csv").unlink())
    assert not cards.outside


def test_a_full_disk_explains_itself(look):
    assert look("BR-7K4T")[0].outside["kind"] == "full"


def test_a_list_by_depot_names_one_source(look):
    assert look("BR-F1R6")[0].one_source["value"] == "GDN-03"


def test_a_list_by_reason_does_not_name_a_source(look):
    def edit(folder):
        for file in folder.glob("logs/*.log"):
            file.write_text(file.read_text().replace("by depot:", "by reason:").replace("depot=", "reason="))

    assert look("BR-F1R6", edit)[0].one_source is None


def test_a_row_in_a_closures_table_explains_low_volume(look):
    assert look("BR-9T5V")[1]["status"] == "false_alarm"


def test_a_closure_on_another_day_explains_nothing(look):
    other_day = swap("repo_snapshot/calendar/closures.csv", "2026-04-27", "2026-05-27")
    assert look("BR-9T5V", other_day)[1]["status"] == "real_incident"


def test_a_lowered_number_is_linked_to_the_metric_of_the_same_name(look):
    cards, _ = look("BR-3N7F")
    assert "replicas" in next(c for c in cards.changes if c["id"] == "INF-1187")["link"]


def test_a_metric_inside_its_range_links_nothing(look):
    def edit(folder):
        rows = (folder / "metrics.csv").read_text().splitlines()
        (folder / "metrics.csv").write_text("\n".join(r for r in rows if ",replicas," not in r) + "\n")

    cards, _ = look("BR-3N7F", edit)
    assert not next(c for c in cards.changes if c["id"] == "INF-1187")["link"]


def second(cards):
    return [(f["component"], f["change_id"], f["kind"]) for f in cards.others]


def test_a_second_fault_is_explained_by_its_own_error_or_change(look):
    assert second(look("BR-P8S6")[0]) == [("airline_weight_push", None, "expired")]
    assert second(look("BR-H2J9")[0]) == [("depot_board_publish", "CHG-3390", None)]


def test_a_second_fault_without_a_telling_error_stays_open(look):
    def edit(folder):
        file = folder / "logs/airline_weight_push.log"
        file.write_text("".join(x for x in file.read_text().splitlines(True) if "expired" not in x))

    cards, _ = look("BR-P8S6", edit)
    assert (
        second(cards) == [("airline_weight_push", None, None)]
        and "may follow from the first fault" in cards.others[0]["text"]
    )


def test_each_fault_gets_its_own_fix(tmp_path):
    def solve(name):
        return run_incident(SET / name, tmp_path, "none")

    package = solve("BR-P8S6")
    other = package["diagnosis"]["other_faults"][0]
    assert "k31e8" in package["remediation"]["stop_the_leak"]["change_summary"]
    assert other["fix"].startswith("Renew what expired") and other["proposed_diff"] is None
    other = solve("BR-H2J9")["diagnosis"]["other_faults"][0]
    assert "+                  memory: 2Gi" in other["proposed_diff"]


@pytest.mark.parametrize(
    "line, level",
    [
        ("01-21 14:08:48.000 E board container terminated", "ERROR"),
        ("01-21 14:08:48.000 I board rendering 40 stops", None),
        ("2026/08/05 12:17:16 sftp try 1: connection timed out after 60s", "ERROR"),
        ("2026/08/05 12:17:16 publish finished, exit code 0", None),
        ("2026/08/05 12:17:16 publish stopped, exit code 137", "ERROR"),
        ("2026/08/05 12:17:16 taking exit 12 to depot", None),
    ],
)
def test_lines_that_say_a_job_stopped(line, level):
    assert _level(line) == level


def edit_file(name, old, new):
    lines = [f"--- a/{name}", f"+++ b/{name}", "@@ -1,2 +1,2 @@", *("-" + x for x in old), *("+" + x for x in new)]
    return SimpleNamespace(files=[SimpleNamespace(path="x.diff", lines=lines)])


@pytest.mark.parametrize(
    "name, old, new, same",
    [
        (
            "a.java",
            ["long d = now - e.at();", "return d <= MAX;"],
            ["long gap = now - e.at();", "return gap <= MAX;"],
            True,
        ),
        (
            "a.java",
            ["long d = now - e.at();", "return d <= MAX;"],
            ["long d = now - e.at();", "return d <= MIN;"],
            False,
        ),
        ("a.sql", ["ORDER BY ts DESC"], ["ORDER BY ts DESC  -- newest wins"], True),
        ("a.sql", ["SELECT weight_g, weight_g / 2"], ["SELECT mass_g, mass_g / 2"], False),
        ("a.sql", ["LEFT JOIN depots AS d"], ["JOIN depots AS d"], False),
        ("a.yaml", ["let a = 1", "b: a"], ["let c = 1", "b: c"], False),
    ],
)
def test_an_edit_is_cosmetic_only_if_the_code_still_does_the_same(name, old, new, same):
    assert cosmetic(edit_file(name, old, new), "x.diff") is same


def test_a_logged_loss_is_linked_to_an_edit_of_the_same_kind():
    cards = build_cards(load(SET.parent / "heldout3" / "WU-2CFQ"))
    assert "removed as duplicates" in next(c for c in cards.changes if c["id"] == "0bd4f3")["link"]


def test_an_expired_certificate_outranks_a_change_that_a_healthy_run_followed(tmp_path):
    package = run_incident(SET.parent / "heldout6" / "HQ-2P7C", tmp_path, "none")["diagnosis"]
    assert package["root_cause"]["change_id"] is None and "expired" in package["root_cause"]["mechanism"]
    assert package["confidence"] == "Medium"
