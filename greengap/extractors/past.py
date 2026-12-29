"""Finds past incidents that resemble this one. A match can suggest a hypothesis. It proves nothing."""

from .changes import distinctive


def similar_incidents(bundle, errors, component, config, limit=3):
    now = distinctive(
        " ".join([str(bundle.signal.get("message", "")), component or "", *(e["signature"] for e in errors[:5])]),
        config,
    )
    found = []
    for past in bundle.past_incidents:
        text = " ".join(str(v) for k, v in past.items() if not k.startswith("_"))
        shared = now & distinctive(text, config)
        if len(shared) >= 2:
            found.append(
                {
                    "id": str(past.get("id") or past.get("incident_id") or f"{past['_path']}:{past['_line']}"),
                    "shared": sorted(shared),
                    "text": text[:600],
                    "path": past["_path"],
                    "line": past["_line"],
                }
            )
    return sorted(found, key=lambda p: -len(p["shared"]))[:limit]
