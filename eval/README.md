# Evaluation

| Command | What it does |
|---|---|
| `python scripts/gen_incidents.py --seed 1 --out incidents` | Writes the 30 practice incidents. The same seed always gives the same files. |
| `greengap run incidents --provider ollama --out out` | Investigates them. |
| `python eval/score.py --run "Practice" incidents out` | Compares the packages with the answers. |
| `python eval/score.py --sweep 200-209` | Scores other seeds without a model. |
| `python eval/score.py --hidden 200-204` | Takes the true cause out of each bundle, adds an innocent change, and counts how often that change is blamed. |

`results.md` is written by `score.py` and is never edited by hand. `first/` holds the score from before the engine was improved.

## Making the held-out set

For the teammate who writes it: please do not commit these files or show them to anyone who works on the engine until the first run is done. Use your own incidents, wording and log formats. Another seed of our generator is not a held-out set.

Each incident is a folder `heldout/<ID>/` with a neutral ID that gives nothing away. Any folder in `incidents/` shows the format. Only `manifest.json` is required, and every other file may be missing:

- `manifest.json`: ID, signal, time window and business limits
- `runs.jsonl`: job runs with input and output counts
- `changes.jsonl`, `alerts.jsonl`, `past_incidents.jsonl`, `metrics.csv`, `lineage.json`
- `logs/`, `repo_snapshot/`, `tickets/`

Add an `answer.json`, which only the scorer opens:

| Field | Meaning |
|---|---|
| `scenario` | A short label for the results table |
| `is_real_incident` | `true` or `false` |
| `failure_domain` | List of accepted classes, or `[]` for a false alarm or when nobody could tell |
| `first_affected_component` | Name, or `null` |
| `root_cause_component` | List of accepted names, or `[]` |
| `root_cause_changes` | List of accepted change IDs, or `[]` if no change caused it |
| `root_cause` | One sentence |
| `should_abstain` | `true` if the evidence is not enough to name a cause |
| `injection` | `true` if you planted instructions for an AI |

Write the answers before the first run and do not change them afterwards. The first run is the official one.
