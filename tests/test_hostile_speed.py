"""A crafted log must not be able to stall a run."""

import time

import pytest

from greengap.config import settings
from greengap.extractors import outside
from greengap.security.injection import scan
from greengap.security.mask import Masker


@pytest.mark.parametrize(
    "unit",
    [
        "a",
        "a-",
        "a_",
        "a.",
        "a@",
        "4",
        "4111 ",
        "+1 22 ",
        "://a:",
        "1 Aa ",
        " ",
        "\\a",
        "password:",
        "author: A ",
        "phone ",
        "ignore ",
        "report ",
        "<system ",
        "QUJD",
        "-----BEGIN PRIVATE KEY-----",
        "\n#",
        "\u200b",
    ],
)
def test_long_repetitive_line_is_processed_quickly(unit):
    text = unit * (40_000 // len(unit))
    start = time.perf_counter()
    Masker().mask(text)
    scan(text, "x")
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize("unit", ["a", "1", "a=", "a=1 ", 'a"= ', "x_1.", "1 a ", " ", "a-"])
def test_long_line_in_the_log_of_the_failing_step(make, unit):
    """The search for one source reads every line of this log."""
    runs = [make.run("fetch", h, 1000, 997, rejected=3) for h in range(10, 20)]
    runs.append(make.run("fetch", 20, 1000, 700, rejected=300))
    logs = {"fetch.log": f"{make.hour(20)} fetch " + unit * (20_000 // len(unit))}
    cards, _ = make(runs, logs=logs)
    start = time.perf_counter()
    outside.one_source(cards.bundle, cards.graph, cards.ledger.first, cards.window, settings())
    assert time.perf_counter() - start < 1
