# Changelog

## New look for the reports (29 Dec 2026)

- The report opens with a headline panel and a row of pipeline steps that marks where the fault is. The list page shows the totals first.
- Saved reports were redrawn from the same packages. No result changed.
- Reports and packages of the first live run and of interrupted runs were removed. Their traces and usage stay, because the usage table counts them.

## File coverage and time limit (29 Dec 2026)

- The package lists every file with whether it was read in full. A file with invalid characters was counted as read before. Files that were not read in full limit confidence to Medium.
- Files and folders named like an answer key, such as `answers.json` or `answer_key.md`, are never opened. Before, only `answer.json` was.
- The 10-minute limit includes the wait for the first word of a reply. One practice run had taken 10.8 minutes.
- The Level 1 agent refuses an answer until every file was read. This was added after the Level 1 submission.

The diagnosis scores did not change on any set.

## Second faults explained, and logged losses linked to edits (29 Dec 2026)

- A second fault is explained by its own change or error, and gets its own draft fix. A failure without such a sign is described as one that may follow from the first.
- An error of the second fault no longer decides the fix for the first. A mistyped weight limit had been answered with "renew the credential".
- An edit is linked to a logged loss of the same kind, such as a changed join to filtered rows or a shorter key to duplicates.
- An edit that only renames a local variable or changes a comment is not linked to a loss, and the model is not asked about it.
- Lines such as `OOMKilled`, `giving up`, `exit code 137` and one-letter error levels are read as errors.
- High confidence needs a change that came right before the trouble. A step's own name no longer counts as a link.

Fifth held-out set (mostly two faults), first score: 1 right of 8, the same as before this work. With `--quick` the model blamed an innocent change once. Sixth set, first score: 7 right of 12, against 5 for the engine before and 3 for the first engine.

## The model reads the changes that the rules leave open (29 Dec 2026)

- `--quick` runs the rules first. The model then only judges what an open change does to the records, and its answer is tested with the edit turned round.
- A later step that got records and still failed is listed as a separate fault, with its cause marked as not established.

Fourth held-out set, first score: 9 right, 8 stopped, 1 wrong, with and without the model. The engine from before all fixes also got 9, so these changes did not raise the score on new incidents. The failing step of both second faults was named, which the engine before this change did not do.

Fixed after the fourth set, with its incidents in view (now 14 right, 3 stopped, 1 wrong):

- A step that gave up on a failing cloud service was called a false alarm, because every record arrived in the end.
- A full disk can be named as a cause without a change.
- A log that lists lost records by place, such as "by depot: X=3211", can name one source.
- A table of closing days in the repository can explain a low volume.
- An edited number is linked to the metric of the same name, such as `maxReplicas` and the number of replicas.
- A release without a diff is judged by the edit of the commit that it names.
- A very long log line without spaces is read about ten times faster.

## Defects found in an audit (29 Dec 2026)

- The report server failed on packages from before `other_faults` existed, so `serve --out out/practice` showed only the list. All saved packages open again, and a test opens each one.
- `greengap watch` crashed on a failed run without counts and on a run that was still going. It now also notices a job that suddenly reads nothing, reads the database in one transaction, waits when the platform is busy, and starts each copy in an empty folder.
- A path in the platform's database could replace the manifest of the copied incident. It can now only reach the snapshot folder.
- One crafted log line could stall a run for minutes, because of text patterns added the same day. They are bounded now.
- Very long names and very large counts could stop a run.
- A correct fix for a file that the change itself had broken was thrown away, and so was one for YAML with custom tags.
- Log lines without a year from late December were dated a year late in a January incident.
- The report no longer scrolls sideways on a phone.

The diagnosis scores did not change on any set.

## Overlapping faults, fixes tried on a copy, and a live pipeline (29 Dec 2026)

- A package names a second fault at another step when that fault has a cause of its own.
- A proposed diff is tried on a copy of the file in memory, and the package shows the result. A model no longer writes edits.
- `greengap watch` reads a running pipeline from a read-only SQLite connection and investigates an abnormal signal. `./run.sh live` shows it.
- An error can point to an edit of the setting that it is about, such as an out-of-memory kill to a lower memory limit.
- Locks left by an earlier run, expired credentials and wrong clocks can be named as a cause without a change.
- Volumes are compared with the same time of day when a job runs several times a day. Dates such as 11/02/2026 are read.

Second held-out set, first score with the rules: 5 right, 6 stopped, 1 wrong. With the live model: 6 right, 4 stopped, 2 wrong. Third set, first score: 5 right, 9 stopped, 4 wrong. With the rules, the engine from before all fixes also got 5 on each, so the fixes did not carry over to new incidents.

Fixed after the third set, with its incidents in view (now 9 right, 8 stopped, 1 wrong):

- A normal run with an undeclared filter was taken as the start of the fault, which cleared the real change.
- A job that also reads a lookup table hid its own loss.
- A service that visibly refuses requests now outranks a change that a healthy run already followed.
- A calendar entry such as "10 of 58 depots open" can explain a low volume.
- Notes to "automated assistants" are flagged.

One false alarm that the first engine closed is now left open: a complaint with balanced counts needs a person.

## General fixes after the first held-out score (29 Dec 2026)

- A cause can now be outside the company: a service that refuses or limits requests, also in a step above the loss, or one source, such as a partner or a site, that nearly all lost records belong to.
- A removed or edited join condition counts as an edit that can add or remove rows. A storage or retention rule counts as one that can empty the input.
- A change is placed at the failing step when that step uses the resource that the change edits, such as a bucket or a service account.
- A change between the last healthy run and the first bad one is never too old, also when the job runs once a week.
- A tiny loss above a much larger one is no longer taken as the first fault.
- Opening hours, and approved amounts in a ticket, can explain an unusual volume. Balanced counts no longer close a complaint about wrong values.
- A root cause that cites only counts is rejected, because counts show the effect.
- Playbooks can name the kind of file that a confirmed change edits, in `file_patterns`.
- Two more timestamp formats are read.

The rules now get all 12 incidents of the first held-out set right. That figure says little, because the fixes were made with those incidents in view. A second held-out set was written for a fair test.

## First held-out score (29 Dec 2026)

12 incidents written by a separate AI helper that was not shown the engine. Live model: 3 right, 6 stopped without a cause, 3 wrong. Rules only: 3 right, 8 stopped, 1 wrong. The engine did not change. The tables and reasons are in `eval/heldout.md`.

## Repository clean-up (29 Dec 2026)

- `.gitattributes` keeps every file unchanged on checkout. Before, Git for Windows could change the line endings, which broke `run.sh` and made every replay fail with "a different version of this incident".
- The report server answers a request with a malformed `Content-Length` with status 413. Before, it dropped the connection.
- The README now has the problem, how it works, the settings and the next steps. `PLAN.md` became `docs/DECISIONS.md`, without the finished schedule and questions.
- The fourth Level 1 sample moved from `misleading_change/` to the other three in `greengap_round1/incidents/`.
- The Python code now has short lines, formatted with ruff. The settings are in `pyproject.toml`.
- The diagnosis did not change.

## Easier reports and one command to run them (28 Dec 2026)

The list of incidents now explains itself, suggests four incidents to open first, and groups the rest by result. Each report has a menu, numbered steps from the record counts to the decision, and a link to the next incident without a decision. The pages still have no JavaScript. `./run.sh demo` investigates the practice incidents and shows the reports. `run.sh` now uses Python when it is installed, and Docker only when it is not, because the Docker image is untested. The diagnosis did not change.

## Edits written by a model are no longer recommended (27 Dec 2026)

A package with an edit that a model wrote now recommends more investigation and says that an engineer must check or rewrite the edit. Before, it recommended approval. Exact reversals built by code keep their recommendation. This came after the final live score and does not touch the diagnosis: a replay of the 30 recorded runs gave the same diagnoses and drafts, with a new recommendation in the seven packages that hold such an edit.

Reports of a replayed run now say RECORDED REPLAY at the top.

## Live score after the new checks (27 Dec 2026)

Second live score with qwen2.5:7b on the same 30 practice incidents: 29 right, 1 stopped without a cause (the clock error), 0 wrong. All 13 answers with High confidence were right. With the true cause removed from 8 bundles, no innocent change was blamed. Three incidents run three times each gave the same conclusion every time. The rules alone also get 29 of 30. The engine did not change for this score.

Reading the drafted edits by hand showed a fault that the score does not measure: six of the seven edits written by the model are useless or harmful. The tables and details are in `eval/results.md`.

## Checks on the model's answers after the first live score (27 Dec 2026)

First live score with qwen2.5:7b on the 30 practice incidents: 25 right, 1 stopped without a cause, 4 wrong, one of them with High confidence. The rules alone get 29 right, 1 stopped and 0 wrong. With the true cause removed from 8 bundles, the model blamed an innocent change in 3. The tables are in `eval/first/live.md`. The changes apply to every answer, from the model or the rules:

- A root cause may not name, or cite as its only change, a change that nothing connects to the effect.
- The component must be one that the named change touches, or the step where the fault first shows. Before, the model could name a table.
- A root cause that rests only on the alert, the SLA or the lineage is rejected.
- If one change is clearly the strongest suspect, the answer must confirm or reject it.

We played the recorded model answers through the new checks. The four wrong answers and the stop were rejected, and the rules then gave the right result. All three wrong blames were rejected too. One correct answer was lost: the model had named the clock error without evidence that connects it. A replay cannot show how the model would respond to the new objections, so this is not a new live score.

Replay also failed on a copy of the practice set, because the fingerprint included the modification time of the scoring key. Replay now uses a hash that is the same on every machine.

## Engine changes after the first practice score (26 Dec 2026)

First score without a model, on the 30 practice incidents: 16 right, 14 stopped without a cause, 0 wrong. The tables are in `eval/first/`. An earlier run had given the same totals, but the counts in some generated log lines did not match the run records, so the generator was corrected and the score taken again. Nothing in the answer keys changed afterwards. The changes below are rules about kinds of evidence, and `tests/test_no_hardcoding.py` checks that no text from the practice incidents is in the engine.

- Log lines that give a reason but no count now link a change to a loss, with the amount taken from the run records.
- When records vanish without a log entry, an edited line that can cause this (a join, a filter, a write mode) links a change to the loss. The amount stays unproven, so confidence is at most Medium.
- A schedule that was paused or switched off now explains runs that stopped.
- An error in which another service gives up is reported as an outage of that service, but only when no recent change could explain it.
- A planned event explains a jump in filtered records only if it names the step, the filter and about the right share. It never explains records that were lost, late or rejected.
- "The job failed" no longer outweighs a specific class such as permissions or rate limits.
- A change that nothing connects to the effect now gives Low confidence, even if the model names it.
- Host names with a port and library names in error messages are no longer mistaken for field names.

A second check found a fault in the first version of these rules. With the true cause removed from each bundle and an innocent change added at the failing step, that change was blamed in 21 of 162 incidents, 2 of them with High confidence. The rules had trusted a change's summary. They now need an edited line, and the same check gives 0 of 162.
