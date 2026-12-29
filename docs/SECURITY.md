# Security

## What we protect against

1. The agent changes something in the systems that it investigates.
2. Text inside an incident steers the agent.
3. Secrets or personal data leave the machine or end up in a report.
4. A fix is applied without a person's decision.

## Read-only

- The model gets ten tools, and all of them read data that is already in memory. There is no tool that writes, deletes, runs a command or opens a network connection.
- Every call goes through `greengap/tools/proxy.py`. A name that does not start with `list`, `get`, `read`, `search` or `compare` is blocked and logged as `attempted_write`.
- GreenGap hashes all paths, file modes and contents before and after each run. Both hashes are in the package. For `answer.json`, the scoring key, it hashes only the size and the time, because the engine may never open it.
- `run.sh` mounts the incident folder read-only when it uses Docker.
- `greengap watch` opens the platform's database with `mode=ro`, so SQLite refuses every write, and reads it in one transaction. A file path from the database that would leave the snapshot folder stops the look with an error.
- A proposed diff is tried on text in memory. No code from an incident is ever run. `scripts/local_platform.py try-fix` does run SQL, on a temporary copy of the demo database, and only a person starts it.
- A run writes only to its output folder. Decisions are written there too, by the `decide` command or the report server.

## Instructions hidden in data

- Incident text reaches the model inside `<untrusted_data>` tags, and text cannot close the tag.
- `greengap/security/injection.py` flags attempts to override rules, change roles, ask for approval or steer the conclusion. It also checks invisible characters, Base64 and phrases split over lines. Flags appear in the package under `security_flags`.
- Evidence that contains such text limits confidence to Medium.
- If the model is misled, code still checks its answer, and it still has no tool that acts and no part in the approval.

In the practice set, both incidents with planted instructions were flagged and there were no false flags in the other 28.

## Secrets and personal data

- `greengap/security/mask.py` replaces passwords, tokens, keys, credentials in URLs, email addresses, phone numbers, card numbers, names in labelled fields and street addresses while the files are loaded. The same value always gets the same placeholder, such as `<SECRET_1>`.
- Text is masked a second time right before each model call, and again in traces and packages.
- Service account names stay visible, because they are evidence in permission incidents.
- The default model runs on your computer. If you choose Gemini, masked text goes to Google. We have never run that mode.
- API keys come from the environment or `.env`, which git ignores.

## Human approval

- The run ends at the package. `decision.chosen` in the package is always empty.
- A decision holds the hash of the package. If the package changes, the report asks for a new decision.
- The report server accepts connections from your own computer only, checks the host and origin of each request, and needs a token to record a decision. Reports contain no JavaScript, and every value is escaped.
- A model does not write edits. If `fix.model_edits` is switched on, such an edit is never recommended for approval.

## Known gaps

- Masking and flags rely on patterns. A name in free text, or a secret in an unusual form, can get through. So can an instruction in unusual words or another language.
- `greengap watch` keeps a copy of the platform's records in `out/live/`. That copy is not masked, like any incident folder that you pass in. Only your user account can open it, and git ignores it.
- The reviewer types a name, and nothing verifies it. There is no login.
- The package and the decision are plain files. Anyone who can write to the output folder can change them, and the hash only shows a mismatch between the two.
- We tested these defences ourselves. Nobody else has attacked them.
