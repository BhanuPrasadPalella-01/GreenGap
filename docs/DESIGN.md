# GreenGap design

## Problem

A pipeline can report success while records go missing. An alert shows a symptom, and engineers then search logs, configuration and recent changes by hand. GreenGap does that search read-only and hands a human one package: what broke, why, how sure it is, and what to change.

## Architecture

```mermaid
flowchart LR
  B[Incident folder] --> L[Load, mask, flag, hash]
  L --> E[Evidence cards: ledger, changes, errors, lineage, freshness]
  E --> T[Triage: real or false alarm, class, severity]
  T --> A[Model investigates with read tools]
  A --> G{Claim checks and guards}
  G -- rejected, up to 3 times --> A
  G -- still rejected --> R[Rules decide, same checks]
  G -- passed --> C[Confidence from fixed rules]
  R --> C
  C --> F[Draft fix and recovery: NOT APPLIED]
  F --> P[JSON, HTML, trace]
  P --> H((Human decides))
```

It is plain Python without an agent framework. Code does the counting and the checking. The model chooses what to read and proposes an explanation.

## Why this shape

Published studies of AI agents for root cause analysis shaped the design:

| Finding | What we did |
|---|---|
| In 1,675 runs over five models, the most common failures, such as invented readings of data and incomplete exploration, appeared in every model. Prompt changes alone did not fix them [1]. | Checks run in code, after the model answers. |
| Extracting evidence with fixed code before the model reasons raised the correct rate on the OpenRCA benchmark to 40.6 to 43.9%, from at most 15.2%, with 15 to 26 times fewer tokens [2]. | Evidence cards are built before the first model call. |
| Simple harnesses that let the model choose its calls beat agents with fixed procedures, 65 to 77% against 16 to 53% on three mid-tier models [3]. | Playbooks are checklists. The model picks its own tool calls within a budget. |

These figures come from other systems and data. They say nothing about how accurate GreenGap is.

## Evidence cards

Each card has an ID, a source file and line numbers. The main one is the **conservation ledger**. For every job it compares records in, records out, and records that were rejected, late, deduplicated or filtered, with the job's own healthy runs as a baseline. The first step where the numbers stop adding up is where the fault first shows.

The **change fit test** asks three questions about every recent change. Is it at or upstream of the fault? Did it happen before the fault began? Is it large enough to explain the loss? A clear "no" on place or time clears the change. Three times "yes" makes it a prime suspect. This is how a harmless recent change avoids the blame.

When no change fits, GreenGap looks for a cause outside: a service that refuses requests, or one source that at least 80% of the lost records belong to.

The other cards cover log errors, lineage, freshness, alerts, metrics, planned events and past incidents.

## Tools

The model can call `list_evidence`, `get_evidence`, `read_file`, `search`, `get_lineage`, `get_ledger`, `get_changes`, `get_metric`, `compare_runs` and `search_past_incidents`. All calls pass through a proxy that accepts only names starting with a read verb. It logs anything else as an attempted write.

## Guards

Claims that cite unknown evidence, or numbers that are not in the evidence they cite, are removed. The answer must then pass these checks:

| Guard | Rejects |
|---|---|
| Coverage | An answer given before every type of evidence was opened. Files are checked apart from this: see below |
| Grounding | A root cause whose evidence was removed, or that rests only on the alert, the SLA, the lineage or, without a change, on counts |
| Consistency | A verdict, hypotheses and root cause that disagree |
| Change | A change that does not exist, was cleared, or has nothing that connects it to the effect |
| Upstream | A cause that lies downstream of the place where records first go missing |
| Suspect | An answer that ignores a strong suspect |

A rejected answer goes back to the model with the reason. After three rejections the rule-based diagnosis is used, and it must pass the same checks. The package states who decided.

## Rules first, then the model

With `--quick`, the rules diagnose first. If they leave a real incident open, `judge.py` asks the model one narrow question about each open change at the right place and time that has a recorded edit: what does this edit do to the records? Code compares the predicted effect with the measured one. Then it asks again with the edit turned round and without its description. A model that expects the same damage from both directions did not read the edit, so its answer is dropped. A change is named only if exactly one passes, it goes through the same checks, and confidence stays at Medium or lower.

We tested this on 40 incidents with the true cause removed. Without the second question the model blamed an innocent change in 2 of them, and with it in none. After later fixes the count was 0 of 53, but the model was asked in only 4 of those. The second question also costs right answers: on set 3 the model found 4 changes without it and 2 with it.

## Which files were read

Two checks answer two questions. The loader opens every file in the incident folder before the model starts, and the package lists the result for each one in `files_checked`:

- **read**: every byte was opened and decoded as text.
- **partial**: the file is over 5 MB, or some bytes are not valid text.
- **not read**: a binary file, a symbolic link, or a file that could not be opened.
- **left out**: a file or folder named like an answer key. It is never opened.

A file that is partial or not read limits confidence to Medium. The coverage check is about the model: it must open every type of evidence that the code found, but not every file.

## Confidence

The model's own rating is never read. Fixed rules set the level:

- **Low** is the start. If nothing is confirmed, GreenGap names no cause and asks for more investigation.
- **Medium** needs two independent sources, such as run records and logs. A ledger built from a log counts as a log.
- **High** needs a change that came right before the trouble and fits on place, time and size with at most 5% of the affected records unexplained, or three independent sources when no records are missing.
- Contradicting evidence, another suspect that fits, or evidence that contains planted instructions limits the level to Medium.

The package lists each rule that was applied.

## Playbooks and fixes

Each of the nine failure classes is one YAML file with signals, a checklist, fixes, risks, validation and rollback. A tenth file handles unknown classes. A new class needs no code change (see `ADDING_A_CLASS.md`).

A proposed edit is the exact reversal of the recorded change or a corrected lateness limit. In a review by hand, six of seven edits written by the model were useless or harmful, so `fix.model_edits` is off. `sandbox.py` tries each diff on a copy of the file in memory: it must fit in exactly one place, and a Python, JSON, YAML or TOML file must still parse. No code is run.

If another step loses records for a reason of its own, the package names that second fault with its evidence, and says that it needs its own fix. The cause can be a change at that step, one source, or an error of its own, such as an expired certificate. Each such fault gets its own draft fix. A later step that failed without such a sign is listed as a failure that may follow from the first one.

Every fix and recovery plan is marked NOT APPLIED. The run ends when the package is written, and a person approves, rejects or asks for more investigation.

## Security

Text is masked while it is loaded, so the model, the trace and the report only see masked text. Incident text is wrapped as untrusted data, and lines that look like instructions to an AI are flagged. The main defence against such text is structural, in line with published advice to rely on design patterns [4]: there is no tool that writes, and the model has no part in the approval. `SECURITY.md` has the details.

## Live pipeline

`greengap watch` opens a platform's SQLite database with `mode=ro`, so the database itself refuses writes. It compares the share of records that each job keeps with earlier runs. When a job fails or leaves its usual share, it writes the runs, logs, changes, lineage and job files to an incident folder under `out/live/`, and the normal investigation starts. `scripts/local_platform.py` is a small pipeline with real SQL jobs to try this on.

## Efficiency

The final live run used a median of 142 seconds and about 20,000 tokens per incident on a laptop, with `qwen2.5:7b`. The longest took 645 seconds, because a slow reply could run past the limit. The wait for its first word now counts. The caps are 25 model calls, 40 tool calls, 250,000 tokens and 10 minutes for the investigation. Rules alone take about 0.1 seconds.

## Evaluation

The generator writes 30 scenarios: all nine classes, false alarms, planted instructions, innocent changes, missing data and an unexplained leak. A test checks that no incident ID, component, root cause or log message from them appears in the engine.

| Practice, 30 incidents | Right | Stopped | Wrong |
|---|---|---|---|
| Rules, first score | 16 | 14 | 0 |
| Rules, final | 29 | 1 | 0 |
| Live model, first score | 25 | 1 | 4 |
| Live model, final | 29 | 1 | 0 |

- All 13 High-confidence answers in the final live run were right.
- With the true cause removed, the final model run blamed an innocent change in 0 of 8 incidents. The first run did so in 3 of 8.
- Three incidents run three times each gave the same conclusion every time.
- On 300 more generated incidents, the rules got 290 right, stopped on 10 and got none wrong.

The engine was improved between the first and final scores, on incidents by the same author. These are results on known problems. Separate Claude helpers that were not shown the engine wrote six held-out sets. These are the first runs:

| Held-out | Right | Stopped | Wrong |
|---|---|---|---|
| Set 1 (12), live model / rules | 3 / 3 | 6 / 8 | 3 / 1 |
| Set 2 (12), live model / rules | 6 / 5 | 4 / 6 | 2 / 1 |
| Set 3 (18), rules | 5 | 9 | 4 |
| Set 4 (18), rules / rules first with `--quick` | 9 / 9 | 8 / 8 | 1 / 1 |
| Set 5 (8, mostly two faults), rules / `--quick` | 1 / 1 | 7 / 6 | 0 / 1 |
| Set 6 (12), rules / `--quick` | 7 / 7 | 4 / 4 | 1 / 1 |

General fixes followed each set, but the engine from before all fixes also got 5 right on set 2 and on set 3, and 9 on set 4. More rules did not help there. On set 6 the same old engine got 3 and the current one 7, on 12 incidents.

## Known limits

- The model adds explanation but has not improved accuracy over the rules. A stronger model might, and we have not tested one.
- It usually stops when a change only came just before the fault, and nothing else links the two.
- The live connection reads one SQLite layout. All incidents so far are synthetic.
- Two independent sources can still be wrong together.
- Masking and flagging rely on patterns.

## References

1. Kim et al., *Why Do AI Agents Systematically Fail at Cloud Root Cause Analysis?*, arXiv 2602.09937, 2026.
2. Wang et al., *EviRCA: Decoupling Evidence Extraction from Reasoning for Microservice Root-Cause Analysis*, arXiv 2609.19825, 2026.
3. Bi et al., *Free to Look, Free to Reason: Simple LLM Harnesses Outdiagnose Hand-Crafted Root Cause Analysis Agents*, arXiv 2610.35767, 2026.
4. Beurer-Kellner et al., *Design Patterns for Securing LLM Agents against Prompt Injections*, arXiv 2506.08837, 2025.
