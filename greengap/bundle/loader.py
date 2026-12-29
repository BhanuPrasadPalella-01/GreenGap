"""Loads an incident folder into memory. Text is masked here, before anything else sees it.

Loading is tolerant: missing files, broken lines and unreadable files become entries
in `gaps`, which the package reports. Nothing in the folder can stop a run.
"""

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..security.injection import scan
from ..security.mask import Masker
from ..security.readonly import hash_bundle, is_answer_file
from . import adapters

MAX_FILE_BYTES = 5_000_000
MAX_JSON_DEPTH = 40
RECORDS = ("alerts", "metrics", "runs", "changes", "past_incidents")
EXPECTED = ("alerts", "logs", "metrics", "runs", "changes", "lineage")
TIMESTAMP = re.compile(
    r"\s*\[?(\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:[.,]\d+)?)?)?(?:Z|[+-]\d\d:?\d\d)?)\]?\s+(.+)"
)


@dataclass
class TextFile:
    path: str
    section: str
    lines: list[str]


@dataclass
class Bundle:
    incident_id: str
    format: str
    hash_before: str
    masker: Masker
    signal: dict = field(default_factory=dict)
    window: dict = field(default_factory=dict)
    business: dict = field(default_factory=dict)
    alerts: list[dict] = field(default_factory=list)  # records carry "_path" and "_line"
    metrics: list[dict] = field(default_factory=list)
    runs: list[dict] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)
    past_incidents: list[dict] = field(default_factory=list)
    lineage: dict = field(default_factory=lambda: {"nodes": [], "edges": []})
    files: list[TextFile] = field(default_factory=list)  # every readable file, masked
    gaps: list[str] = field(default_factory=list)
    reading: list[dict] = field(default_factory=list)  # {"path", "status", "reason"} for every file in the folder
    security_flags: list[dict] = field(default_factory=list)


def safe_id(text):
    """Incident IDs come from untrusted files and become folder names under out/."""
    cleaned = re.sub(r"[^A-Za-z0-9._\-]+", "_", str(text)).strip("._-")[:80] or "incident"
    return cleaned + "_" if cleaned.lower() in ("decisions", "live") else cleaned


def load(folder):
    root = Path(folder)
    if not root.is_dir():
        raise NotADirectoryError(f"not an incident folder: {folder}")
    hash_before, gaps, reading = hash_bundle(root), [], []
    raw = _read_files(root, gaps, reading)
    adapter = adapters.choose(set(raw))
    sections = {path: adapter.section(path) for path in raw}
    parsed = {path: _parse(path, sections[path], text, gaps) for path, text in raw.items()}

    masker = Masker()
    for path, text in raw.items():  # first pass finds secrets, so that the second masks every repeat
        masker.mask(path)
        masker.mask(text)
        masker.mask_obj([record for _, record in parsed[path]])

    flags = [f for path, text in raw.items() for f in _scan(path, text, parsed[path])]
    bundle = Bundle(incident_id="", format=adapter.NAME, hash_before=hash_before, masker=masker)
    manifest = {}
    for path, text in raw.items():
        name, section = masker.mask(path), sections[path]
        bundle.files.append(TextFile(name, section, masker.mask(text).split("\n")))
        records = [(line, masker.mask_obj(record)) for line, record in parsed[path]]
        if section == "manifest" and records and not manifest:
            manifest = records[0][1]
        elif section == "lineage":
            _add_lineage(bundle, records, name, gaps)
        elif section in RECORDS:
            getattr(bundle, section).extend({**_tidy(record), "_path": name, "_line": line} for line, record in records)
        elif section == "signal" and not bundle.signal:
            bundle.signal = {"type": "unknown", "source": name, "message": masker.mask(text).strip(), "ts": None}
            if records:
                bundle.signal["ts"] = records[0][1].get("ts")

    for key in ("signal", "window", "business"):
        value = manifest.get(key)
        if isinstance(value, dict):
            setattr(bundle, key, value)
        elif value is not None:
            gaps.append(f"manifest field {key!r} is not an object and was ignored")
    bundle.incident_id = safe_id(manifest.get("incident_id") or masker.mask(root.resolve().name))
    present = set(sections.values())
    gaps.extend(f"no {name} provided" for name in EXPECTED if name not in present)
    if not bundle.signal:
        gaps.append("no signal provided")
    bundle.gaps = [masker.mask(g) for g in gaps]
    bundle.reading = [{**r, "path": masker.mask(r["path"])} for r in reading]
    bundle.security_flags = [
        {**f, "source": masker.mask(f["source"]), "text": masker.mask(f["text"])[:300]} for f in flags
    ]
    return bundle


def _tidy(record):
    """Give the fields that every extractor relies on a predictable type."""
    record = dict(record)
    for key in ("id", "component"):
        value = record.get(key)
        if isinstance(value, bool) or not isinstance(value, (str, int, float)) or not str(value).strip():
            record.pop(key, None)
        else:
            record[key] = str(value).strip()
    if "files" in record:
        files = record["files"] if isinstance(record["files"], list) else [record["files"]]
        record["files"] = [f for f in files if isinstance(f, str)]
    return record


def _read_files(root, gaps, reading):
    """Return {path: text}. A file counts as read only if every byte of it was opened and decoded as text. Anything
    less is "partial" or "not read", with the reason, and is listed in `gaps` too."""
    raw = {}

    def note(name, status, reason=""):
        reading.append({"path": name, "status": status, "reason": reason})
        if reason:
            gaps.append(f"{name}: {reason}")

    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():  # a link could point outside the bundle
            note(name, "not read", "symbolic link was not followed")
        elif not path.is_file() or path.name == ".DS_Store":
            continue
        elif is_answer_file(name):  # never opened, so it cannot become evidence
            reading.append({"path": name, "status": "left out", "reason": "it is named like an answer key"})
        else:
            try:
                with path.open("rb") as handle:
                    data = handle.read(MAX_FILE_BYTES + 1)
            except OSError as error:
                note(name, "not read", f"could not be read ({error.strerror})")
                continue
            if b"\0" in data[:8192]:
                note(name, "not read", "binary file was not read")
                continue
            cut = len(data) > MAX_FILE_BYTES
            text = data[:MAX_FILE_BYTES].decode("utf-8", "replace")
            if cut:
                note(name, "partial", f"only the first {MAX_FILE_BYTES} bytes were read")
            elif "\ufffd" in text and "\ufffd".encode() not in data:
                note(name, "partial", "some bytes are not valid text and were replaced")
            else:
                note(name, "read")
            raw[name] = text.replace("\r\n", "\n").replace("\r", "\n")
    return raw


def _parse(path, section, text, gaps):
    """Return [(line, record)] for sections that hold records."""
    if section not in (*RECORDS, "manifest", "lineage", "signal"):
        return []
    text = text.removeprefix("\ufeff")
    suffix = path.lower().rsplit(".", 1)[-1]
    if suffix == "csv":
        return _parse_csv(path, text, gaps)
    if suffix in ("jsonl", "ndjson"):
        return _parse_jsonl(path, text, gaps)
    if suffix == "json":
        try:
            data = _load_json(text)
        except (ValueError, RecursionError):
            records = _parse_jsonl(path, text, [])
            if not records:
                gaps.append(f"{path}: invalid or too deeply nested JSON")
            return records
        if isinstance(data, dict) and section in RECORDS:  # {"alerts": [...]} is a common wrapper
            lists = [v for v in data.values() if isinstance(v, list)]
            data = lists[0] if len(lists) == 1 else data
        items = data if isinstance(data, list) and section != "lineage" else [data]
        good = [(1, item) for item in items if isinstance(item, (dict, list) if section == "lineage" else dict)]
        if len(good) < len(items):
            gaps.append(f"{path}: {len(items) - len(good)} entries are not objects and were ignored")
        return good
    if section == "lineage":
        return [
            (n, {"chain": [p.strip() for p in line.split("->")]})
            for n, line in enumerate(text.split("\n"), 1)
            if "->" in line
        ]
    found = [(n, TIMESTAMP.match(line)) for n, line in enumerate(text.split("\n"), 1)]
    return [(n, {"id": f"{path}:{n}", "ts": m[1], "summary": m[2]}) for n, m in found if m]


def _load_json(text):
    data = json.loads(text)
    level = [data]
    for _ in range(MAX_JSON_DEPTH):
        level = [
            child for v in level if isinstance(v, (dict, list)) for child in (v.values() if isinstance(v, dict) else v)
        ]
        if not level:
            return data
    raise ValueError("nested too deeply")


def _parse_jsonl(path, text, gaps):
    records = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        try:
            item = _load_json(line)
        except (ValueError, RecursionError):
            item = None
        if isinstance(item, dict):
            records.append((number, item))
        else:
            gaps.append(f"{path} line {number}: not a JSON object, ignored")
    return records


def _parse_csv(path, text, gaps):
    reader = csv.DictReader(io.StringIO(text))
    records = []
    try:
        for row in reader:
            if None in row or None in row.values():
                gaps.append(f"{path} line {reader.line_num}: wrong number of columns, ignored")
            else:
                records.append((reader.line_num, row))
    except csv.Error as error:
        gaps.append(f"{path} line {reader.line_num}: {error}")
    return records


def _add_lineage(bundle, records, path, gaps):
    nodes, edges = bundle.lineage["nodes"], bundle.lineage["edges"]
    for _, record in records:
        if isinstance(record, list):
            record = {"edges": record}
        chain, listed_edges, listed_nodes = (
            v if isinstance(v, list) else [] for v in map(record.get, ("chain", "edges", "nodes"))
        )
        found = [[a, b] for a, b in zip(chain, chain[1:]) if isinstance(a, str) and isinstance(b, str)]
        for edge in listed_edges:
            if isinstance(edge, dict):
                pairs = (("upstream", "downstream"), ("from", "to"), ("source", "target"))
                edge = next(([edge[a], edge[b]] for a, b in pairs if a in edge and b in edge), None)
            if isinstance(edge, list) and len(edge) == 2 and all(isinstance(n, str) for n in edge):
                found.append(edge)
            else:
                gaps.append(f"{path}: an edge could not be read and was ignored")
        edges.extend(e for e in found if e not in edges)
        listed = [n.get("id") or n.get("name") if isinstance(n, dict) else n for n in listed_nodes]
        for node in [*listed, *(n for e in found for n in e)]:
            if isinstance(node, str) and node not in nodes:
                nodes.append(node)


def _scan(path, text, records):
    """Scan the raw text, then parsed strings, where JSON escapes could hide something."""
    flags = scan(path, path, 0) + scan(text, path)
    seen = {(f["line"], f["pattern"]) for f in flags}
    if path.lower().endswith((".json", ".jsonl", ".ndjson")):
        for line, record in records:
            for value in _strings(record):
                for f in scan(value, path, line):
                    f["line"] = line
                    if (line, f["pattern"]) not in seen and not any(
                        f["pattern"] == g["pattern"] and f["text"] in g["text"] for g in flags
                    ):
                        seen.add((line, f["pattern"]))
                        flags.append(f)
    return flags


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, (dict, list)):
        for item in (*value.keys(), *value.values()) if isinstance(value, dict) else value:
            yield from _strings(item)
