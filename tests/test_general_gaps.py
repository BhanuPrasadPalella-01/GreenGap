"""Gaps that the fourth held-out set showed, each with the case that must not trigger it."""

import shutil
from pathlib import Path

import pytest

from greengap.bundle.loader import load
from greengap.config import settings
from greengap.extractors.cards import build_cards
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
