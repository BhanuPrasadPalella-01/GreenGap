"""A crafted log must not be able to stall a run."""

import time

import pytest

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
