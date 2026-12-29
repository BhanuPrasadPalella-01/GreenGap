"""Records what a human decided. Only the decide command and the local server call this. A run never does."""

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from .package.schema import OPTIONS
from .security.mask import Masker


class DecisionError(Exception):
    pass


def package_folder(out, incident_id):
    """The folder that holds the package. A replay counts only when there is no original run."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._\-]*", incident_id):
        raise DecisionError("this is not a valid incident ID")
    for folder in (Path(out) / incident_id, Path(out) / incident_id / "replay"):
        if (folder / "package.json").is_file():
            return folder
    raise DecisionError(f"there is no package for {incident_id}")


def fingerprint(folder):
    return hashlib.sha256((Path(folder) / "package.json").read_bytes()).hexdigest()


def load(out, incident_id):
    try:
        found = json.loads((Path(out) / "decisions" / f"{incident_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def record(out, incident_id, decision, by, comment="", seen=None):
    """`seen` is the start of the hash of the package that the person looked at."""
    folder = package_folder(out, incident_id)
    current = fingerprint(folder)
    by, comment = _line(by), str(comment).strip()
    if decision not in OPTIONS:
        raise DecisionError(f"the decision must be one of {', '.join(OPTIONS)}")
    if not by or len(by) > 100:
        raise DecisionError("give the name of the person who decides, in at most 100 characters")
    if len(comment) > 2000:
        raise DecisionError("the comment is longer than 2000 characters")
    if seen is not None and (len(seen) < 12 or not current.startswith(seen)):
        raise DecisionError("the package changed after you opened it. Read the new version, then decide")
    package = json.loads((folder / "package.json").read_text(encoding="utf-8"))
    target = Path(out) / "decisions" / f"{incident_id}.json"
    earlier = load(out, incident_id)
    if earlier is None and target.exists():
        raise DecisionError(f"{target} exists but cannot be read, so nothing was changed")
    entry = {
        "incident_id": incident_id,
        "decision": decision,
        "decided_by": by,
        "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "comment": Masker().mask(comment),
        "recommended_decision": package["summary"]["recommended_decision"],
        "package_sha256": current,
        "fix_applied": False,
        "earlier_decisions": [*earlier.pop("earlier_decisions", []), earlier] if earlier else [],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_suffix(".tmp")
    draft.write_text(json.dumps(entry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(draft, target)
    return entry


def _line(text):
    return " ".join("".join(c if c.isprintable() else " " for c in str(text)).split())
