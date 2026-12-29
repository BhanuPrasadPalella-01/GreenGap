"""Writes USAGE_DECLARATION.md from the usage.json and trace.jsonl of every committed run."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETS = [
    ("first_live", "First live run: practice, hidden cause and repeats"),
    ("practice", "Final practice run"),
    ("hidden_cause", "Final run with the true cause hidden"),
    ("repeat", "Final repeats"),
    ("interrupted", "Runs interrupted by sleep, then run again"),
    ("no_model", "Practice without a model"),
    ("heldout", "Held-out set"),
    ("heldout_no_model", "Held-out set without a model"),
    ("heldout2", "Second held-out set"),
    ("heldout2_no_model", "Second held-out set without a model"),
    ("heldout3_no_model", "Third held-out set without a model"),
    ("heldout4", "Fourth held-out set, rules first and model for open changes"),
    ("heldout5", "Fifth held-out set, rules first and model for open changes"),
    ("heldout6", "Sixth held-out set, rules first and model for open changes"),
]


def runs(folder, seen):
    """Each run once. A repeat that is a copy of a practice run, and a replay, use no new tokens."""
    for path in sorted((ROOT / "out" / folder).rglob("usage.json")):
        start = json.loads((path.parent / "trace.jsonl").open(encoding="utf-8").readline())
        key = start["incident_id"], start["ts"]
        usage = json.loads(path.read_text(encoding="utf-8"))
        if usage["mode"] != "replay" and key not in seen:
            seen.add(key)
            yield usage


def main():
    seen, rows, models, total = set(), [], set(), [0] * 6
    for folder, title in SETS:
        found = list(runs(folder, seen))
        if not found:
            continue
        models |= {(u["provider"], u["model"]) for u in found if u["model"]}
        numbers = [
            len(found),
            *(sum(u[k] for u in found) for k in ("llm_calls", "tool_calls", "tokens_in", "tokens_out", "wall_clock_s")),
        ]
        total = [a + b for a, b in zip(total, numbers)]
        rows.append((title, numbers))
    line = lambda title, n: f"| {title} | " + " | ".join(f"{x:,}" for x in n[:5]) + f" | {n[5] / 60:,.1f} |"
    text = (ROOT / "scripts" / "usage.md").read_text(encoding="utf-8")
    table = "\n".join(
        [
            "| Runs | Incidents | Model calls | Tool calls | Tokens in | Tokens out | Minutes |",
            "|---|---|---|---|---|---|---|",
            *(line(*r) for r in rows),
            line("**Total**", total),
        ]
    )
    names = ", ".join(f"`{m}` through {p}" for p, m in sorted(models))
    (ROOT / "USAGE_DECLARATION.md").write_text(
        text.replace("{table}", table).replace("{models}", names), encoding="utf-8"
    )


if __name__ == "__main__":
    sys.exit(main())
