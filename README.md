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
- Drafts a fix and a recovery plan, marked NOT APPLIED, and records what a person decides.

## Quick start

You need Python 3.11 or newer. You do not need an API key or a language model.

```bash
git clone https://github.com/BhanuPrasadPalella-01/GreenGap
cd GreenGap
./run.sh demo
```

This investigates the 30 practice incidents in a few seconds. Then open http://127.0.0.1:8080/ in a browser. The page suggests which incidents to open first.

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
| `out/` | Packages and traces from all scored runs. See one set with `./run.sh serve --out out/practice` |
| `scripts/` | The incident generator and the usage report |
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

Scored against answer keys that the engine never opens. Details are in [eval/results.md](eval/results.md) for the 30 practice incidents and [eval/heldout.md](eval/heldout.md) for the 12 held-out ones.

| | Right | Stopped without a cause | Wrong |
|---|---|---|---|
| Practice, first live run | 25 | 1 | 4 |
| Practice, final live run | 29 | 1 | 0 |
| Practice, rules only | 29 | 1 | 0 |
| **Held-out, first live run** | **3** | **6** | **3** |
| **Held-out, rules only** | **3** | **8** | **1** |

In the final live practice run, all 13 answers with High confidence were right, every planted instruction was flagged, no incident file changed, and the longest incident took 10.8 minutes.

Read these figures with care:

- The same author wrote the engine and the practice incidents, and the engine was improved after its first scores. The figures do not predict results on other incidents.
- The held-out score is much lower, and it is the better guide to new incidents. A separate Claude helper that was not shown the engine wrote that set, not a person. GreenGap missed causes outside the company, a deleted join condition, a public holiday and a complaint about wrong dates. Its one answer with High confidence was right.
- The local model has not made the diagnosis more accurate than the rules. On the held-out set it was wrong more often.
- The score does not cover the drafted fixes. We read all 13 drafted edits. The six exact reversals of a change were good. Of the seven written by the model, six were useless or harmful. GreenGap now warns about such edits and does not recommend approval. The scored packages in `out/practice/` still show the old recommendation, and `out/updated/` holds the new versions.

## Safety

- The agent has read tools only. Any other call is blocked and logged.
- Each package holds a hash of the incident folder before and after the run.
- Secrets and personal data are masked before anything reaches a model, a trace or a report.
- Text in logs, tickets and commits that looks like an instruction to an AI is flagged and not followed.
- A run ends at the package. Only a person can record a decision.

[docs/SECURITY.md](docs/SECURITY.md) explains each point and its limits.

## Limits

- It reads files. There is no connection to live platforms such as BigQuery or Airflow, and no connection to Git hosting.
- It has only seen synthetic incidents.
- Clock errors are not diagnosed: GreenGap stops and asks for more investigation.
- Masking and instruction flags use patterns, so unusual forms can slip through.
- The reviewer's name is typed and not verified. There is no login.
- Nobody has tested the drafted fixes by running them.

## Next steps

None of this is built yet:

- Fix the gaps that the held-out set showed, then test on new incidents written by a person.
- Test the Docker image and Windows.
- Diagnose clock errors.
- Read from live platforms such as BigQuery and Airflow, with read-only access.
- Try drafted fixes on a copy of the data before a person sees them.

## More

- [docs/DECISIONS.md](docs/DECISIONS.md): the choices we made and why
- [docs/ADDING_A_CLASS.md](docs/ADDING_A_CLASS.md): add a failure class with one YAML file
- [USAGE_DECLARATION.md](USAGE_DECLARATION.md): models, tokens, time and AI tools used
- [eval/README.md](eval/README.md): how to repeat the evaluation
- [CHANGELOG.md](CHANGELOG.md): what changed

Run the tests with `.venv/bin/pip install -e ".[dev]"` and then `.venv/bin/python -m pytest`.

The Level 1 submission was developed in [Abhiram-ch7/Green-Gap_AI-](https://github.com/Abhiram-ch7/Green-Gap_AI-). Its documents said that code forces the agent to read every file, but the submitted `agent.py` has no such check. Level 2 does check that every type of evidence was read.

## Team

Chunduru Venkata Abhiram, Bhanu Prasad Palella and Gullanki Bhagya Lakshmi.

MIT licence.
