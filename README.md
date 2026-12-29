# GreenGap

GreenGap investigates incidents in data platforms. It reads an incident folder, finds where records went missing and what caused it, cites the evidence, and drafts a fix for a human to approve. It never applies anything.

Built for Level 2 of the IITM FedEx SMART Center Hackathon.

![A GreenGap report: record counts, recent changes, impact, proposed fix and the decision buttons](docs/report.png)

## The problem

A data pipeline can report SUCCESS on every job while records go missing. In the practice incident above, 39,281 shipment scans entered one job and 27,262 came out. No job failed. Someone then has to search logs, configuration and recent changes by hand to find out why.

## What GreenGap does

- Counts the records in and out of every job, and finds the first one where the numbers stop adding up.
- Tests every recent change on place, time and size, so that a harmless change is not blamed for being recent.
- Lets a language model investigate with read-only tools, or works without a model.
- Checks each claim in code. A claim without real evidence is removed, and a weak answer goes back to the model.
- Sets the confidence with fixed rules, and names no cause when the evidence is not enough.
- Names a second, separate fault when another step loses records for a reason of its own.
- Drafts a fix and a recovery plan, marked NOT APPLIED, tries an exact reversal on a copy of the file in memory, and records what a person decides.
- Watches a running pipeline through a read-only connection, and investigates when a job starts to behave unlike before.

## Quick start

You need Python 3.11 or newer. You do not need an API key or a language model.

```bash
git clone https://github.com/BhanuPrasadPalella-01/GreenGap
cd GreenGap
./run.sh demo
```

This investigates the 30 practice incidents in a few seconds. Then open http://127.0.0.1:8080/ in a browser. The page suggests which incidents to open first.

To see it work on a pipeline that is running, use:

```bash
./run.sh live
```

This builds a small SQL pipeline in a SQLite database, runs it, and lets someone break a job. Every job still reports SUCCESS. GreenGap opens the database read-only, notices the missing records and writes a package. The fix can then be tried on a copy of the database with the command that is printed.

[docs/RUNNING.md](docs/RUNNING.md) has the steps for Windows, what to look at in a report, and what to do if something goes wrong. This was tested from a fresh clone on macOS. Windows is untested. The Docker image, which is used only when Python is missing, has not been built or tested.

## How it works

```mermaid
flowchart LR
  A[Incident folder] --> B[Load, mask, hash]
  B --> C[Count records, test changes]
  C --> D[Model or rules investigate]
  D --> E{Checks in code}
  E -- not accepted --> D
  E -- accepted --> F[Confidence, draft fix]
  F --> G[Report and trace]
  G --> H((A person decides))
```

It is plain Python 3.11 without an agent framework. It uses pydantic to validate data, PyYAML for settings and playbooks, httpx to call the model, and Jinja2 for the reports. The default model is `qwen2.5:7b` in Ollama. The tests use pytest. [docs/DESIGN.md](docs/DESIGN.md) explains each part.

| Folder | Contents |
|---|---|
| `greengap/` | The engine, with its playbooks, prompts and report templates |
| `tests/` | Automated tests |
| `incidents/` | 30 generated practice incidents |
| `eval/` | The scorer and the results |
| `out/` | Packages and traces from the scored runs. `first_live/` and `interrupted/` keep only the traces and usage of older runs. See one set with `./run.sh serve --out out/practice` |
| `heldout/`, `heldout2/`, `heldout3/`, `heldout4/`, `heldout5/`, `heldout6/` | 80 incidents written by separate helpers that were not shown the engine |
| `scripts/` | The incident generator, the small live pipeline and the usage report |
| `docs/` | Running, design, decisions, security, and how to add a failure class |
| `greengap_round1/` | The Level 1 submission |

## Where to find each deliverable

| Deliverable | Where |
|---|---|
| Code | `greengap/`, with tests in `tests/` |
| Design document | [docs/DESIGN.md](docs/DESIGN.md) |
| Approval packages | `package.json` and `report.html` in each folder of `out/practice/`. Seven have newer versions in `out/updated/` |
| Reasoning traces | `trace.jsonl` in the same folders |
| Usage declaration | [USAGE_DECLARATION.md](USAGE_DECLARATION.md) |
| Results | [eval/results.md](eval/results.md) |

## Use a language model

The default is `qwen2.5:7b` in [Ollama](https://ollama.com), which runs on your own computer. Nothing leaves the machine.

```bash
ollama pull qwen2.5:7b
./run.sh incidents/INC-934A3
```

An incident takes about 2.5 minutes on an Apple M4 with 16 GB. If GreenGap cannot reach the model, the rules decide and the package says so.

| Mode | How | Status |
|---|---|---|
| Local model | default | Measured below |
| No model | `--provider none` | Measured below |
| Rules first | `--quick`: the model only reads the edits of changes that the rules leave open, in seconds | Measured below |
| Replay of a recorded run | `--replay out/practice/<ID>/trace.jsonl`, Python only | Tested |
| Gemini | `--provider gemini`, with `GEMINI_API_KEY` in `.env` | Code only. Never run with a real key |

No setting is required. These two are optional, in the environment or in `.env` (copy `.env.example`):

| Variable | Use |
|---|---|
| `GEMINI_API_KEY` | Needed only for `--provider gemini` |
| `OLLAMA_URL` | Address of Ollama, if it is not `http://localhost:11434/api/chat` |

## Run it on your own incident

```bash
./run.sh path/to/incident
```

Pass one incident folder, or a folder of them. `manifest.json` names the incident, and these files are read if they exist: `runs.jsonl`, `changes.jsonl`, `alerts.jsonl`, `metrics.csv`, `lineage.json`, `past_incidents.jsonl`, `logs/`, `repo_snapshot/`, `tickets/`. The folders in `incidents/` show the format. Missing files are listed as gaps in the package. For any other layout, GreenGap guesses the role of each file from its name.

Each run writes four files to `out/<incident>/`:

| File | Contents |
|---|---|
| `package.json` | The approval package. Its schema is `greengap/package/schema.json` |
| `report.html` | The same content for people, with a one-screen summary first |
| `trace.jsonl` | Every step: tool calls, evidence, hypotheses, blocked calls |
| `usage.json` | Model, tokens, calls and time |

To decide from the command line, use `.venv/bin/greengap decide <ID> APPROVE --by "Your name"`. The report shows the exact command. A decision is saved in `out/decisions/` and changes nothing else.

## Results

Scored against answer keys that the engine never opens. Details are in [eval/results.md](eval/results.md) for the 30 practice incidents and in [heldout.md](eval/heldout.md), [heldout2.md](eval/heldout2.md), [heldout3.md](eval/heldout3.md), [heldout4.md](eval/heldout4.md), [heldout5.md](eval/heldout5.md) and [heldout6.md](eval/heldout6.md) for the held-out ones. Every held-out row is the first run on that set.

| | Right | Stopped without a cause | Wrong |
|---|---|---|---|
| Practice, first live run | 25 | 1 | 4 |
| Practice, final live run | 29 | 1 | 0 |
| Practice, rules only | 29 | 1 | 0 |
| **Held-out set 1 (12), live** | **3** | **6** | **3** |
| **Held-out set 1, rules only** | **3** | **8** | **1** |
| **Held-out set 2 (12), live** | **6** | **4** | **2** |
| **Held-out set 2, rules only** | **5** | **6** | **1** |
| **Held-out set 3 (18), rules only** | **5** | **9** | **4** |
| **Held-out set 4 (18), rules only** | **9** | **8** | **1** |
| **Held-out set 4, `--quick`** | **9** | **8** | **1** |
| **Held-out set 5 (8, mostly two faults at once), rules only** | **1** | **7** | **0** |
| **Held-out set 5, `--quick`** | **1** | **6** | **1** |
| **Held-out set 6 (12), rules only** | **7** | **4** | **1** |
| **Held-out set 6, `--quick`** | **7** | **4** | **1** |
| **All 80 held-out incidents, rules only** | **30** | **42** | **8** |

In the final live practice run, all 13 answers with High confidence were right, every planted instruction was flagged, no incident file changed, and the longest incident took 10.8 minutes. That is over the limit of 10 minutes for an investigation: the wait for the first word of a slow reply was not counted. It is now, and the runs were not repeated.

Read these figures with care:

- The same author wrote the engine and the practice incidents, and the engine was improved after its first scores. The figures do not predict results on other incidents.
- The held-out score is much lower, and it is the better guide to new incidents. Separate AI helpers that were not shown the engine wrote those sets, not a person.
- We fixed general gaps after each set. The fixes solved the incidents we had seen, but up to set 4 they did not raise the score on the next one: the engine from before all fixes also got 5 right on set 3 and 9 on set 4, which is an easier set. On set 6 they did, from 3 to 7 of 12, which is one small set. We expect about the same on new incidents: a right conclusion in 3 or 4 of 10, and otherwise mostly a stop with the changes to check first.
- After the last fixes, the rules get 30 of 30 on practice, and 12, 12, 10 (of 18), 14 (of 18), 4 (of 8) and 8 (of 12) on the held-out sets, with 1 wrong in each of sets 3, 4 and 5. These incidents were in view, so the figures are not a fair test.
- The local model has not made the diagnosis more accurate than the rules. On set 1 it was wrong in two more incidents. On set 2 it got one more right and one more wrong. With `--quick` it added no right conclusion on sets 4 to 6, and on set 5 it blamed a renamed variable. Code now sets such renames aside.
- One answer with High confidence was wrong on set 6. High now needs a change that came right before the trouble.
- The score does not cover the drafted fixes. We read all 13 drafted edits. The six exact reversals of a change were good. Of the seven written by the model, six were useless or harmful. GreenGap no longer asks a model for edits, so a package holds an exact reversal or a corrected lateness limit, or no diff. The scored packages in `out/practice/` still hold the old edits.

## Safety

- The agent has read tools only. Any other call is blocked and logged.
- Each package holds a hash of the incident folder before and after the run.
- Secrets and personal data are masked before anything reaches a model, a trace or a report.
- Text in logs, tickets and commits that looks like an instruction to an AI is flagged and not followed.
- A run ends at the package. Only a person can record a decision.

[docs/SECURITY.md](docs/SECURITY.md) explains each point and its limits.

## Limits

- The live connection reads one SQLite layout, that of the small pipeline in `scripts/`. There is no connection to BigQuery, Airflow or Git hosting.
- It has only seen synthetic incidents.
- It usually stops when the only sign of the cause is that a change came just before the fault.
- A second fault is named only if it has a clear cause of its own, or if a later step fails outright. Both overlapping faults in held-out set 3 were missed in the first run. On the first run of set 5, the second failing step was named in 3 of 6 incidents and its cause in 1.
- When counts contradict each other and nothing else looks wrong, it can call a false alarm where a person should look.
- Masking and instruction flags use patterns, so unusual forms can slip through.
- The reviewer's name is typed and not verified. There is no login.
- Trying a fix on a copy shows that the diff fits and the file can still be read. Only the small live pipeline can also rerun its jobs on a copy.

## Next steps

None of this is built yet:

- Test on real incidents, or on incidents written by a person.
- Try a stronger model on the held-out sets, because more rules did not help with new incidents.
- Test the Docker image and Windows.
- Read from BigQuery and Airflow with read-only access.

## More

- [docs/DECISIONS.md](docs/DECISIONS.md): the choices we made and why
- [docs/ADDING_A_CLASS.md](docs/ADDING_A_CLASS.md): add a failure class with one YAML file
- [USAGE_DECLARATION.md](USAGE_DECLARATION.md): models, tokens, time and AI tools used
- [eval/README.md](eval/README.md): how to repeat the evaluation
- [CHANGELOG.md](CHANGELOG.md): what changed

Run the tests with `.venv/bin/pip install -e ".[dev]"` and then `.venv/bin/python -m pytest`.

The Level 1 submission was developed in [Abhiram-ch7/Green-Gap_AI-](https://github.com/Abhiram-ch7/Green-Gap_AI-). Its documents said that code forces the agent to read every file, but the submitted `agent.py` had no such check. We added it to `greengap_round1/agent.py` on 29 December 2026, after the Level 1 submission, and the traces there are from before.

In Level 2, code reads every file, and the package lists each one as read, partly read, not read or left out. The model has to open every type of evidence, not every file.

## Team

Chunduru Venkata Abhiram, Bhanu Prasad Palella and Gullanki Bhagya Lakshmi.

MIT licence.
