"""Level 1 format: signal.txt plus loose text files in one folder."""

from . import generic

NAME = "level1"


def matches(paths):
    return "signal.txt" in paths and "manifest.json" not in paths


def section(path):
    return "signal" if path == "signal.txt" else generic.section(path)
