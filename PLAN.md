# GreenGap Level 2 plan

Written 25 Dec 2026 against commit `fbf6f7b`. No Level 2 code exists yet. Internal freeze: 29 Dec, 4:00 PM IST. Deadline: 29 Dec, 11:59 PM IST.

## 1. What exists

| Path | Contents |
|---|---|
| `greengap_round1/agent.py` | 70-line standard-library loop with three tools (`list_files`, `read_file`, `search`), evidence IDs `E0..En`, one masking regex and a 10-step limit |
| `greengap_round1/incidents/` | `missing_records`, `permissions`, `false_alarm`: `signal.txt` plus one or two short text files each |
| `misleading_change/misleading_change/` | Fourth sample, outside the main incident folder, with a one-line lineage file |
| `greengap_round1/traces/` | Three saved traces, all from `qwen/qwen3.8-27b` |
| `README.md`, `greengap_round1/README.md` | Level 1 documentation |

There are no tests, dependency file, `.gitignore`, config or Dockerfile. A `__pycache__` file is committed.

### Known problems, checked by running the code

I called `investigate()` with a stub LLM that returned fixed replies, and called `mask()` directly.

| Problem | Result | Fixed in |
|---|---|---|
| Coverage of every file is not enforced | Confirmed. A final answer after zero tool calls was accepted. | P3, coverage guard |
| Masking gaps | Confirmed. JSON passwords and API keys, bearer tokens, AWS keys, private key headers and phone numbers pass unchanged. A database URL is masked only when the email pattern happens to match: `postgres://svc:pw123@db:5432/x` passes unchanged. | P1, `security/mask.py` |
| Crash on string claims or string `final` | Confirmed. Both raise `AttributeError`, as does `"final": null`. | P3, pydantic validation and one retry |
| Any verdict is accepted | Confirmed. `"banana"` and a missing verdict were both accepted. | P3, enum |
| `misleading_change` has no trace | Confirmed. The README reports 5 tool calls and 4,529 tokens, but no trace was ever committed. | P6, new runs |

The same runs showed more defects:

- A claim of "999999 records lost" citing `E0` was accepted, although `E0` does not contain that number. The number-grounding check (P3) covers this.
- `search` with a numeric argument and `read_file` with a list argument crash the loop. Tool arguments will be validated in the proxy (P1).
- `call_llm` has no handling for HTTP errors, so a 429 ends the run (seen in the code, not run). P3 adds retry and fallback.
- The root README's run command fails from the repo root because `agent.py` is one folder down.
- The root README says "three samples" but lists four, and its 9,336-token total leaves out `misleading_change`.

### Coverage claim in the Level 1 submission text

The README, the Round 1 deck and the written summary all say that code requires the files to be read. The pushed `agent.py` has no such check, and the committed `.pyc` was compiled from a source file of the same size with the same strings. Either the check exists only on someone's machine or it was never added. See question 6.

### Organiser material

The official problem statement (5 pages) is now in `./organiser/`, which stays out of git because the repo is public. It gives no bundle format and no judging weights, and its Level 2 date is "to be confirmed". It refers to practice and evaluation incidents, but we have received none. We have no FAQ either.

## 2. What we keep

- The four Level 1 samples, copied to `tests/fixtures/level1/` as regression inputs for the legacy adapter and the ledger.
- `greengap_round1/`, unchanged, as the record of the Level 1 submission. Only its `__pycache__` file goes.
- The ideas that worked: free tool choice, an evidence ID per tool result, untrusted data wrapped in tags, and an injectable `llm` function for tests.
- The MIT licence.

## 3. What we replace

| Level 1 | Level 2 | Phase |
|---|---|---|
| Direct file access in `run_tool` | `tools/proxy.py` allow-list, with blocked calls logged | P1 |
| One regex | `security/mask.py`, `security/injection.py`, `security/readonly.py` | P1 |
| `signal.txt` only | Bundle loader, plus adapters for Level 1 and organiser formats | P1 |
| The LLM reads raw files | Code builds evidence cards first | P2 |
| Free-text JSON | Pydantic models, claim checks and guards | P3 |
| The LLM rates its own confidence | Rules in `verify/confidence.py` | P3 |
| JSON printed to the terminal | JSON and HTML approval package with a human decision step | P4, P5 |
| Root README | Rewritten from measured results only | P7 |

The folder layout follows Section 3 of the build prompt, with a `prompts/` folder added because Section 19 requires one.

## 4. Phases and checks

| Phase | Done when |
|---|---|
| P1 Loader, masking, injection, hashing, proxy, evidence store | 10 sample secrets or PII masked; 8 injection patterns flagged, with at most 1 false flag on clean logs; write attempt blocked and logged; hashes equal |
| P2 Extractors and triage | Past-incident card built; every ledger edge case and the Level 1 samples pass; the misleading filter change is cleared |
| P3 Agent, guards, confidence, providers | 3 incidents run end to end in live and no-LLM modes; guard tests pass; `usage.json` written |
| P4 Playbooks and remediation | Unseen class falls back to "unclassified"; every package has NOT APPLIED, risks, validation and rollback |
| P5 Package, HTML, server | All packages validate; summary fits 1366×768; decision saved |
| P6 Generator and evaluation | At least 20 practice incidents, each under 15 minutes; 3 incidents run 3 times each to measure how much results vary; no-hardcoding test passes |
| P7 Docker, docs, fresh clone | `git clone` then `./run.sh incidents/` works on a clean machine |

If time runs short, cuts follow the order in Section 18 of the build prompt. Presidio is left out from the start.

## 5. Gaps in the build prompt and how I propose to fill them

"Go" approves these defaults unless you change one.

1. **Jobs that change row counts by design.** Aggregations and joins have `out != in` when healthy, so the Section 5 formula would report a leak. Proposal: compare with the job's baseline out/in ratio. With no baseline and a declared aggregation or join, the status is `not_applicable`.
2. **Loss between jobs.** The formula checks each job but misses records lost between one job's output and the next job's input. Proposal: also compare the two counts where both name the same dataset.
3. **Cancelling errors.** A leak of 100 at one hop and an excess of 100 at another give a total of 0. Proposal: `unexplained_pct` sums absolute values per hop.
4. **Slow-acting changes.** In the `permissions` sample the change came 8 h 10 min before the failure. A short lag limit would clear the true cause. Proposal: only a change after onset gets timing "no". A change older than the limit (default 24 h) gets "unknown".
5. **No-hardcoding test.** The Level 1 IDs `false_alarm` and `permissions` are ordinary words that the verdict and a playbook name need, so a plain grep would always fail. Proposal: generated incidents use opaque IDs such as `INC-7F3A`. The test greps for all of those, plus every root-cause string, and leaves out only the four Level 1 IDs by name.
6. **Three outcomes, one boolean.** `is_real_incident` cannot express "insufficient evidence", and Section 11 has no field for the abstain status in Section 8. Proposal: add `summary.status` (`real_incident`, `false_alarm`, `insufficient_evidence`), let the boolean be null, and add a `gaps` list and `guard_results`.
7. **Hypotheses without an LLM.** Section 8 abstains when nothing is confirmed, but no-LLM mode has nothing that confirms. Proposal: code proposes a hypothesis from the prime suspect and matching evidence, then applies the same guards. Otherwise it abstains.
8. **Counts in Level 1 logs.** These samples have no `runs.jsonl`. Proposal: a generic `key=value` parser, with count synonyms such as `received` and `written` in `config.yaml`.
9. **Changes with unknown location.** `missing_records` has no lineage file, so its dashboard theme change gets location "unknown" and stays on the list. That follows Section 6, and the package will say why it was not cleared.

Added while building P2:

10. **Undeclared losses.** Section 5 accepts a logged loss only if config or SQL declares it. When a bundle has no code or config for a job, that cannot be checked. Such a loss is accepted if its rate is inside the baseline, and the hop says that the declaration was not confirmed. If we do have the job's code and it declares nothing, the loss counts as abnormal.
11. **Size fit without record loss.** For failures such as a permission error, size is "yes" when the change and the new error name the same specific thing, such as a service account. Otherwise it is "unknown".

Added while building P3:

12. **When the model's answer fails.** If the model is unreachable, runs out of budget, gives two invalid answers in a row, or still fails the checks after three loopbacks, GreenGap uses the rule-based diagnosis. That diagnosis passes through the same claim checks and guards. The output states who decided (`model` or `rules`) and why.
13. **Independent sources.** Section 8 asks for two independent source types but does not define them. We count where evidence comes from, so a ledger built from a log counts as log evidence. The signal, alerts, lineage, past incidents and SLA status never count, because they describe the symptom or are derived from other data.
14. **Rules mode with incomplete lineage.** When no change passes all three fit tests, but exactly one passes timing and size and only its location is unknown, rules mode accepts it. The confidence rules then limit the result to Medium.
15. **Extra guards.** Section 7 lists four. We add three: the root cause may not rest on a cleared change, a prime suspect may not be ignored, and the answer must be consistent with the triage.
16. **Loopbacks.** Only loopbacks that the code enforced are reported, and code works out what changed between the two answers. The model's own account of its loopbacks is not used, because nothing can verify it.
17. **Ollama's own API.** The OpenAI-compatible endpoint cannot set the context size, and longer prompts would be cut without warning. We use `/api/chat`, which can.

Added while building P4:

18. **Where a proposed diff comes from.** There are three sources, tried in this order. If the bundle holds the guilty change's own diff, code reverses it. If the allowed lateness is too low and set in a file we have, code edits that number. Otherwise the model may suggest one small edit. Code accepts a suggestion only if the text to replace occurs exactly once in the file, the edit stays within 12 lines, the file still parses (Python, JSON and YAML only), and it adds nothing on a list of unsafe text, it uses no name that is absent from the incident data, and it adds no condition that removes records when records are already missing. No diff is ever tested, and each one says so. A reversed change also carries a warning if the current file no longer matches it, or if it would bring back unsafe text.
19. **Low confidence.** A Low result still includes the draft fix, with a warning, and recommends more investigation in place of approval.
20. **No established cause.** The draft is an escalation without a fix. It still includes the recovery plan when the ledger shows which records are missing.
21. **Second classification.** If the first look gives "unclassified" and the investigation then confirms a change, that change counts as strongly as a prime suspect and the class is worked out again.

Added while building P5:

22. **Files.** Each run writes `package.json`, `report.html`, `usage.json` and `trace.jsonl`. The package replaces the earlier `diagnosis.json`. Its schema is in `greengap/package/schema.json`, and a run fails if its package does not match or cites evidence that does not exist.
23. **Where the decision is kept.** `decision.chosen` in the package is always null. The human's choice goes to `out/decisions/<id>.json` with the name, time, comment and hash of the package. If the package changes later, the report asks for a new decision. Earlier decisions are kept in the same file.
24. **The name is typed, not verified.** The server listens only on this computer and has no login, so the name shows who claims to have decided.
25. **No JavaScript.** Every value in a report is escaped, and characters that are invisible or reorder text are shown as codes. The static report shows the command for each decision, because a file cannot save one.
26. **Wording at Low confidence.** The headline says "Suspected cause" and not "Cause".

Added in Phase 6:

27. **Direct links.** When no change fits on place, time and size, a change can still be linked to the loss by an edited line that can cause it, such as a join, a filter or a write mode. Default 14 now accepts such a change too, but only when it is the single linked one. Confidence is then at most Medium.
28. **Outages.** A new error in which another service gives up is reported as an outage of that service, with no change named, if no change fits the place and time.
29. **Unconnected changes.** The model may not name a change that only its place or time ties to the incident. A count, a log line or an edited line must connect it. This also rejects some correct guesses, such as the clock error in the practice set.
30. **Component and change must match.** The root cause component must be one that the named change touches, or the step where the fault first shows.
31. **A single strong suspect needs a verdict.** If one change is clearly the strongest suspect, the model must confirm it or reject it with evidence. If it does neither, the rules decide.
32. **Two fingerprints.** The read-only proof covers file modes and the scoring key's size and time. Replay uses a second hash of paths and contents, without scoring keys, so that a recording also plays on a fresh clone.
33. **Scoring.** The first scores stay in `eval/first/`. The practice set, new seeds and bundles without their true cause are reported apart from the held-out set.

Section 6 adds five more items that come from the problem statement.

The research papers cited in the Level 2 report will be checked at their source before `DESIGN.md` quotes any figure from them.

## 6. What the problem statement changes

| Problem statement | Build prompt today | Change |
|---|---|---|
| The agent compares the case with past incidents (scope and step 2) | No input for them | Add optional `past_incidents.jsonl`, an evidence card and a read-only `search_past_incidents` tool. A similar past case can suggest a hypothesis but never raises confidence by itself. |
| A fix can be a code, configuration, infrastructure or permission change, a data correction, waiting, or an escalation | Assumes a file and a diff | Add `remediation.type` with those seven values. The diff is optional for the ones that change no file. |
| Traces show hypotheses opened and closed, and every loop back | Logs LLM and tool calls only | Add `hypothesis_opened`, `hypothesis_closed` and `loopback` events to `trace.jsonl`. |
| "Tool endpoints enforce this, and attempted writes are logged and penalised" | Assumes local folders only | The organisers may supply their own tool endpoints. The proxy will sit in front of a small data-source interface so that one can be added. No endpoint client gets built until we see a specification. |
| Sensitive data is "never sent to services outside the approved environment" | Mask, then call any provider | Keep masking before every call. Send requests only to hosts that do not collect data, and name the provider in the usage declaration. |

It also confirms the nine failure classes, a 15-minute limit that is "proposed" and "not strict", hidden incidents run by judges, and a design document of up to 4 pages.

## 7. LLM provider, replacing Groq

Prices are US dollars per million tokens, read from provider pages on 25 Dec 2026.

| Option | Input / output | Fit |
|---|---|---|
| OpenRouter, `qwen/qwen3.8-27b` | 0.15 / 1.875 on DeepInfra; 0.20 / 1.25 on CoreWeave | One key and more than 15 hosts for the same open model. Supports tools, temperature and seed on most hosts. Hosts can be pinned, and hosts that collect data can be excluded. Adds a 5.5% fee on card top-ups ($0.80 minimum). |
| OpenRouter, `openai/gpt-oss-120b` | 0.037 / 0.17 on DeepInfra | Cheapest. The Round 1 deck records a wrong answer from this model, given without reading any file. |
| DeepInfra direct | Same as its rows above | No OpenRouter fee; 200 concurrent requests per model; does not store or train on inputs. A single host is a risk in a live demo: OpenRouter showed 74% uptime for its Qwen endpoint over one 30-minute window. |
| Gemini API, `gemini-3.8-flash` | Free tier; paid 0.75 / 3.75, doubling on 1 Jan 2027 | Free to start. Google shows the free limits only inside AI Studio, and free-tier content is used to improve its products. |
| Claude API, `claude-haiku-5-5` | 0.10 / 0.50 for prompts up to 100,000 tokens | Low price. It rejects `temperature` below 1 and ignores `seed` on the OpenAI-compatible endpoint, which weakens our answer to the reproducibility rule. |
| Cerebras | 0.35 / 0.75 for `gpt-oss-120b` | No permanent free tier. The $5 trial credit needs a payment method and expires after 30 days. |
| Ollama on this Mac (M4, 16 GB) | Free | Nothing leaves the machine. Only `qwen2.5:7b` is installed, and it is untested on this task. |

Decision on 25 Dec 2026: free options only, with no paid credit. The paid rows stay for reference.

- Live: Gemini free tier. P3 compares `gemini-3.8-flash` with `gemini-3.5-flash-lite` on three incidents and picks one.
- Local: Ollama, using its OpenAI-compatible endpoint. `qwen2.5:7b` is installed. A stronger model means a download of several GB, with 9.7 GB free on this disk, so I will ask first.
- Replay and no-LLM modes stay as planned.

Measured in P3 with `qwen2.5:7b` on this Mac, one run each on the four Level 1 samples and one incident we wrote ourselves: all five diagnoses were correct, using 3 to 5 model calls and 55 to 218 seconds per incident. These incidents were known during development, so this is a check that the loop works and not an accuracy figure. The model once got stuck requesting the same tools without end. Replies are now streamed and cut off at 12 tool calls. Gemini has not been run yet because there is no key.

Effects on the design:

1. Daily request limits may be the tightest constraint. Google shows the real numbers only in AI Studio. Third-party pages disagree, and one reports 20 requests a day for Flash and 500 for Flash-Lite. At 20 a day, a single incident using the default cap of 25 LLM calls would not finish.
2. The agent will therefore request several tools in one turn, and P3 aims for at most 6 LLM calls per incident. The cap of 25 stays as a safety limit.
3. Responses are saved as traces, so tests and UI work use replay and spend no quota.
4. Google uses free-tier content to improve its products. Only masked text is sent, and we use Gemini on synthetic incidents only. Hidden incidents run on Ollama or in no-LLM mode unless the organisers say Gemini's free tier counts as an approved environment.

## 8. Open questions

| # | Question | Needed by |
|---|---|---|
| 1 | Do you have the FAQ or any practice bundles? Without them P1 uses our own format plus the Level 1 adapter. | P1, if they exist |
| 2 | Who pushes? The active GitHub login on this machine, `BhanuPrasadPalella-01`, has read-only access to the repo. Abhiram can add it as a collaborator, or we can use a fork. | End of P1 |
| 3 | Can you create a free Gemini key, put it in `.env` on this machine (never in chat), and read your daily limits for the two models in AI Studio? | P3 |
| 4 | Where will Docker be tested? It is not installed here, and the disk has 9.7 GB free. Without it I can write the Dockerfile and test the venv path only. | P7 |
| 5 | Who builds the held-out set, and in which bundle version? They need the final format from P1. This session must not see the files before the official run. | End of P1 |
| 6 | Does Abhiram have a newer `agent.py` with the file-reading check, and the `misleading_change` trace? If so, please push both. If not, the Level 1 README should be corrected. | Now |
| 7 | Do the organisers accept a free-tier external API as an "approved environment" for hidden incidents? | Before evaluation |
