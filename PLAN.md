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

### Organiser material

None found. The repo and its history contain no bundle, FAQ or problem PDF, and `./organiser/` does not exist. The Level 2 report mentions an official problem statement PDF, but I have not seen it.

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
| P2 Extractors and triage | Every ledger edge case and the Level 1 samples pass; the misleading filter change is cleared |
| P3 Agent, guards, confidence, providers | 3 incidents run end to end in live and no-LLM modes; guard tests pass; `usage.json` written |
| P4 Playbooks and remediation | Unseen class falls back to "unclassified"; every package has NOT APPLIED, risks, validation and rollback |
| P5 Package, HTML, server | All packages validate; summary fits 1366×768; decision saved |
| P6 Generator and evaluation | At least 20 practice incidents, each under 15 minutes; no-hardcoding test passes |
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

The research papers cited in the Level 2 report will be checked at their source before `DESIGN.md` quotes any figure from them.

## 6. Open questions

| # | Question | Needed by |
|---|---|---|
| 1 | Can you put the official problem statement, FAQ and any practice bundles in `./organiser/`? Their format decides the adapter and may change the output schema. | P1 |
| 2 | Who pushes? The active GitHub login on this machine, `BhanuPrasadPalella-01`, has read-only access to the repo. Abhiram can add it as a collaborator, or we can use a fork. | End of P1 |
| 3 | Which model and Groq plan? The build prompt suggests `openai/gpt-oss-120b`; Level 1 used `qwen/qwen3.8-27b`. No Groq or Gemini key is set in this shell. | P3 |
| 4 | Where will Docker be tested? It is not installed here, and the disk has 9.7 GB free. Without it I can write the Dockerfile and test the venv path only. | P7 |
| 5 | Who builds the held-out set, and in which bundle version? They need the final format from P1. This session must not see the files before the official run. | End of P1 |
