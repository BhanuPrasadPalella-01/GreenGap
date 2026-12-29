# Adding a failure class

A failure class is one YAML file in `greengap/playbooks/`. GreenGap loads every file in that folder, so you do not change any code. Until you add a class, an incident of that kind gets the closest existing class, or `unclassified`, which `generic.yaml` handles.

## Example

Save this as `greengap/playbooks/storage_full.yaml`:

```yaml
name: storage_full
version: 1
signals:
  keywords:                       # regular expressions, case is ignored
    - '\bno space left\b'
    - '\bdisk (?:is )?full\b'
    - '\bstorage (?:quota|limit)\b'
  change_types: []                # types from changes.jsonl, such as commit, config, schema, iam, infra
  file_patterns: []               # files that the confirmed change edits, such as '\.sql$'
  ledger_statuses: []             # such as logged_loss, unlogged_leak, excess, zero_output_job_failed
  observations: []                # missing_run, slow_run, volume or one_source
checklist:                        # questions that the model gets at the start
  - Which volume is full, and what filled it?
  - Did its size, or how long files are kept, change before the first error?
typical_evidence:
  - log lines about disk space
fixes:                            # the first one whose conditions hold is used
  - when_change: true
    type: infrastructure
    summary: Revert change {change} in {component}, then plan the space that it needs.
    risks:
      - The volume can fill up again if the amount of data keeps growing.
  - type: escalation
    summary: Ask the team that owns {component} to add space or remove old files.
    risks:
      - The job keeps failing until there is space.
validation:
  - A run of {step} finishes with free space left on the volume.
rollback:
  - Return {component} to its earlier storage setting.
```

Then run an incident:

```bash
./run.sh path/to/incident --provider none
```

## Rules

- `type` is one of `code`, `configuration`, `infrastructure`, `permission`, `data correction`, `waiting` or `escalation`.
- Texts may use `{component}`, `{step}`, `{change}`, `{lateness_now}` and `{lateness_needed}`. A fix is skipped if one of its values is unknown.
- A fix can have the conditions `when` (a regular expression for the change or error text), `when_change`, `ledger` and `observation`. End with a fix that has no condition.
- Set `symptom_only: true` if the signals describe an effect, such as "the job failed". A clear match in another class then wins.
- A file with an unknown field, a bad expression or an unknown placeholder stops GreenGap with a message that names the file.

## How a class is chosen

Each keyword adds up to 4 points, depending on where it appears: a new error counts most, then a prime suspect. Matching change types, ledger statuses and observations add 1 or 2. The class with the most points wins if it has at least 3 points and a lead of 1. Otherwise the class is `unclassified`. The limits are in `greengap/config.yaml`.

A playbook names the class and drafts the fix. It does not decide the root cause, so a new class does not make GreenGap find a cause that it could not find before.

## Before you commit

Write signals for the kind of failure, never for one incident. `tests/test_no_hardcoding.py` fails if a playbook contains text from the practice incidents. `tests/test_cards_and_triage.py` counts the playbooks, so raise that number by one.
