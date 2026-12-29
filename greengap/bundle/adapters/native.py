"""GreenGap's own format: manifest.json plus one file or folder for each kind of record."""

from . import generic

NAME = "greengap"
FILES = {
    "manifest.json": "manifest",
    "alerts.jsonl": "alerts",
    "metrics.csv": "metrics",
    "runs.jsonl": "runs",
    "changes.jsonl": "changes",
    "lineage.json": "lineage",
    "past_incidents.jsonl": "past_incidents",
}
FOLDERS = {"logs": "logs", "repo_snapshot": "code", "tickets": "tickets"}


def matches(paths):
    return "manifest.json" in paths and any(
        p in FILES and p != "manifest.json" or p.split("/")[0] in FOLDERS for p in paths
    )


def section(path):
    return FILES.get(path) or FOLDERS.get(path.split("/")[0]) or generic.section(path)
