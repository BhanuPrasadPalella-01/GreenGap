# Design decisions

The choices behind GreenGap Level 2 and the reasons for them. [DESIGN.md](DESIGN.md) explains how the parts work together.

## What Level 1 taught us

We ran the Level 1 agent (`greengap_round1/agent.py`) with fixed replies in place of a model, and tested its masking directly. These defects shaped Level 2:

| Defect in Level 1 | Level 2 |
|---|---|
| An answer after zero tool calls was accepted | The coverage guard rejects an answer until every type of evidence was read |
| A claim of "999999 records lost" was accepted, although the cited evidence does not hold that number | Every number in a claim must appear in the evidence that it cites |
| Any verdict was accepted, even "banana" | The answer is checked against a schema |
| Claims in an unexpected form, and tool arguments of the wrong type, crashed the loop | Tool arguments and answers are validated, and an invalid answer gets one retry |
| JSON passwords, bearer tokens, cloud keys, private keys and phone numbers were not masked | `security/mask.py` covers each of these |
| The model rated its own confidence | Fixed rules set the confidence |

The four Level 1 samples are regression inputs in `tests/fixtures/level1/`.

## Record counts

1. **Jobs that change row counts by design.** A healthy join or aggregation has different counts in and out. The ledger compares such a job with its own usual ratio. Without a baseline, its status is `not_applicable`.
2. **Loss between jobs.** The ledger also compares what one job wrote with what the next job read, when both name the same dataset.
3. **Errors that cancel out.** A leak of 100 at one step and a surplus of 100 at another add up to 0, so the unexplained share adds absolute values per step.
4. **Losses that nobody declared.** A logged loss is normal only if its rate is inside the baseline. If we have the job's code and it declares no such step, the loss counts as abnormal. If we do not have the code, the step says that this was not confirmed.
5. **Counts in logs.** If the run records hold no counts, they are read from the logs. The words that name each count are in `config.yaml`.

## Which change is to blame

6. **Slow changes.** A change can act hours later. Only a change made after the fault began gets a "no" on timing. One older than 24 hours gets "unknown".
7. **Changes with an unknown place.** Without lineage a change cannot be cleared by its place. It stays on the list, and the package says why.
8. **Size without lost records.** For a failure such as a permission error, the size fits when the change and the new error name the same specific thing, such as a service account.
9. **Direct links.** If no change fits on place, time and size, an edited line that can cause the loss, such as a join, a filter or a write mode, can still link a change to it. It must be the only linked change, and confidence is then at most Medium.
10. **Unconnected changes.** The model may not name a change that only its place or time ties to the incident. This also rejects some correct guesses, such as the clock error in the practice set.
11. **Component and change must match.** The root cause component is one that the named change touches, or the step where the fault first shows.
12. **A strong suspect needs a verdict.** The answer must confirm or reject the strongest suspect, and cite evidence for it. Otherwise the rules decide.
13. **Outages.** A new error in which another service gives up is reported as an outage of that service, with no change named, if no change fits the place and time.

## Who decides, and how sure it is

14. **When the model's answer fails.** GreenGap uses the rule-based diagnosis if the model is unreachable, runs out of budget, gives two invalid answers in a row, or still fails the checks after three attempts to correct it. That diagnosis passes the same checks. The package states who decided and why.
15. **Without a model.** The rules name a change only if it fits in full, or if it is the only one with a direct link. Otherwise they name an outage (13) or no cause.
16. **Independent sources.** Sources are counted by where evidence comes from, so a ledger built from a log counts as a log. The signal, alerts, lineage, past incidents and the SLA never count, because they describe the symptom or come from other evidence.
17. **Three outcomes.** An incident is real, a false alarm, or not clear. `is_real_incident` is null in the last case.
18. **Corrections.** Only corrections that the code asked for are reported, and code works out what changed between two answers. The model's own account cannot be verified, so it is not used.
19. **Second classification.** If the first look gives `unclassified` and the investigation then confirms a change, the class is worked out again with that change.

## Fixes and decisions

20. **Where a diff comes from.** First choice is the exact reverse of the recorded change. Second is a corrected lateness limit. Last is one small edit by the model, which must match the file exactly once, stay within 12 lines, still parse, and add no unsafe text, no unknown names, and no new filter when records are already missing. No diff is ever tested, and each one says so.
21. **Edits by the model.** A package that holds one recommends more investigation. We read seven such edits, and six were useless or harmful.
22. **Low confidence.** The draft fix is still shown, with a warning, and the headline says "Suspected cause".
23. **No established cause.** The draft is an escalation without a fix. It still holds a recovery plan if the ledger shows which records are missing.
24. **Where the decision is kept.** `decision.chosen` in the package is always null. A person's choice goes to `out/decisions/<id>.json` with a name, time, comment and the hash of the package. If the package changes, the report asks for a new decision.
25. **The name is typed.** The server listens only on this computer and has no login, so the name shows who claims to have decided.
26. **No JavaScript.** Every value in a report is escaped, and characters that are invisible or reorder text are shown as codes.

## Testing

27. **No hardcoding.** Practice incidents have neutral IDs. A test searches the engine for every ID, component, root cause and log message in them.
28. **Two fingerprints.** The read-only proof covers file modes, and the size and time of the scoring key. Replay uses a second hash of paths and contents without scoring keys, so that a recording also plays on a fresh clone.
29. **Scoring.** The first scores stay in `eval/first/`. Practice incidents, other seeds and bundles without their true cause are reported apart from the held-out set.

## Which model

We used free options only.

| Option | Decision |
|---|---|
| `qwen2.5:7b` in Ollama | The default. It runs on a laptop with 16 GB, and nothing leaves the machine |
| Gemini free tier | In the code but never run, because we have no key. Google uses free-tier content to improve its products, so use it only for synthetic incidents |
| Recorded replies | For tests and demonstrations. They need no model |
| No model | The rules decide. This is the fastest mode |

GreenGap uses Ollama's own API. The OpenAI-compatible endpoint cannot set the context size, and it would cut longer prompts without a warning.
