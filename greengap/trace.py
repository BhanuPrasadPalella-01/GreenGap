"""Step-by-step trace of one run, written to out/<incident_id>/trace.jsonl. Always masked."""

import json
from datetime import datetime, timezone
from pathlib import Path


class Trace:
    def __init__(self, masker, out_dir=None):
        self.events = []
        self._masker = masker
        self._path = None
        if out_dir is not None:
            self._path = Path(out_dir) / "trace.jsonl"
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text("", encoding="utf-8")

    def log(self, event, **fields):
        record = {
            "step": len(self.events) + 1,
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "event": event,
            **self._masker.mask_obj(json.loads(json.dumps(fields, default=str))),
        }
        self.events.append(record)
        if self._path:
            with self._path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record
