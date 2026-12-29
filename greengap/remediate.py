"""Drafts a fix and a recovery plan. Nothing here is ever applied, and no function here writes a file."""

import difflib
import math
import re
from string import Formatter
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from .extractors.cards import errors_of_others
from .extractors.changes import REVERSIBLE
from .extractors.common import hunks, plain, show
from .extractors.counts import DEAD_LETTER, code_about
from .extractors.freshness import LATENESS
from .playbook import FixType, playbooks
from .sandbox import read_problem, try_on_copy
from .security.injection import scan
from .verify.claims import support

NOT_APPLIED = Literal["NOT APPLIED"]
Lines = Annotated[list[str], Field(min_length=1)]
CHANGE_TYPE_TO_FIX = {
    "commit": "code",
    "code": "code",
    "deploy": "code",
    "schema": "code",
    "config": "configuration",
    "iam": "permission",
    "infra": "infrastructure",
}
SNAPSHOT = "repo_snapshot/"
MODEL_EDIT = "A model drafted this edit."


class Trial(BaseModel):
    check: str
    passed: bool
    detail: str


class StopTheLeak(BaseModel):
    status: NOT_APPLIED = "NOT APPLIED"
    type: FixType
    repo: str | None = None
    file: str | None = None
    change_summary: str
    proposed_diff: str | None = None
    tried_on_copy: list[Trial] = []
    diff_note: str
    risks: Lines
    impacted_components: list[str]
    validation: Lines
    rollback: Lines
    evidence: list[str]


class Recover(BaseModel):
    status: NOT_APPLIED = "NOT APPLIED"
    needed: bool | None  # None when the data cannot tell
    plan: Lines
    risks: Lines
    validation: Lines
    rollback: Lines
    evidence: list[str]


class Remediation(BaseModel):
    status: NOT_APPLIED = "NOT APPLIED"
    playbook: str
    caution: str | None = None
    recommended_decision: Literal["APPROVE", "REQUEST_MORE_INVESTIGATION"]
    stop_the_leak: StopTheLeak
    recover: Recover


def draft(cards, triage, diagnosis, confidence, config, ask=None):
    """`ask(files, summary)` may return a model's suggested edit, or None. Code decides if it becomes a diff."""
    _fix_others(cards)
    if triage["status"] == "false_alarm" and not diagnosis.root_cause and not confidence["abstain"]:
        return _false_alarm(cards, triage, diagnosis)
    if confidence["abstain"] or not diagnosis.root_cause:
        return _undecided(cards, triage, diagnosis, config)

    book, cause = playbooks().get(triage["domain"]) or playbooks()["unclassified"], diagnosis.root_cause
    change = next((c for c in cards.changes if c["id"] == cause.change_id), None)
    values = _values(cards, cause, change)
    fix = _choose(book, cards, change, cause, values)
    fill = lambda texts: [t.format(**values) for t in texts]
    summary, kind = (
        fix.summary.format(**values),
        CHANGE_TYPE_TO_FIX.get(change["type"].lower(), fix.type) if fix.when_change and change else fix.type,
    )
    file, diff, note, evidence = _diff(cards, cause, change, fix, summary, kind, values, config, ask)
    below = [n for n in dict.fromkeys([values["component"], values["step"], *_downstream(cards, cause)]) if n]
    below.sort(key=lambda n: cards.graph.order.get(n, -1))
    if "{lateness" in fix.summary:
        evidence = [*evidence, cards.ids["late", 0]]
    trials = _try(cards, diff, file) if diff else []
    if any(t["check"] == "valid" and not t["passed"] for t in trials):
        diff, note, trials = None, "No diff: the file could not be read after the change.", []
    cautions = (
        ["Confidence is Low. Confirm the cause before anyone acts on this draft."]
        if confidence["level"] == "Low"
        else []
    )
    if apart := [o for o in cards.others if o["change_id"] or o["kind"]]:
        names = ", ".join(o["component"] + (f" (change {o['change_id']})" if o["change_id"] else "") for o in apart)
        notes = [f"This fix covers the first fault only. A separate fault needs its own fix: {names}."]
    else:
        notes = []
    if note.startswith(MODEL_EDIT):
        cautions.append(
            (
                "A model wrote the proposed edit, and such edits are often wrong. Do not apply it as it stands. An "
                "engineer must check or rewrite it first."
            )
        )
    return Remediation(
        playbook=book.name,
        caution=" ".join([*cautions, *notes]) or None,
        recommended_decision="REQUEST_MORE_INVESTIGATION" if cautions else "APPROVE",
        stop_the_leak=StopTheLeak(
            type=kind,
            repo=_repo(cards, change),
            file=file,
            change_summary=summary,
            proposed_diff=diff,
            tried_on_copy=trials,
            diff_note=note,
            risks=fill(fix.risks),
            impacted_components=below,
            validation=[
                "Try the fix on a copy of the affected input, away from production.",
                *fill(book.validation),
                _balance(cards, config),
            ],
            rollback=fill(book.rollback),
            evidence=list(dict.fromkeys([*support(diagnosis), *evidence])),
        ),
        recover=_recover(cards, config),
    )


# --- choosing a fix


def _values(cards, cause, change):
    lateness = cards.freshness["lateness"]["settings"]
    now = [s for s in lateness if re.match(r"(?i)allowed", s["name"])]
    seen = [s["minutes"] for s in lateness if re.match(r"(?i)max", s["name"])]
    first = cards.ledger.first
    late = bool(first and first.anomalous.get("late"))
    enough = late and now and seen and max(seen) > now[-1]["minutes"]
    return {
        "component": cause.component,
        "step": cards.fault["component"] or cause.component,
        "change": change["id"] if change else None,
        "lateness_now": plain(now[-1]["minutes"]) if enough else None,
        "lateness_needed": plain(math.ceil(max(seen))) if enough else None,
    }


OWN_FIX = {
    "source": "Keep the check in {}, store the bad records with a reason, and ask that source to send them again.",
    "expired": "Renew what expired for {}, store it in the secret manager, and set a reminder before the next date.",
    "service": "Contact the owner of the service that {} calls. Keep the failed records and send them when it answers.",
    "full": "Free space on the disk that {} writes to, and add an alert before it fills up again.",
    "clock": "Set the clock that {} relies on, and correct the times that it already wrote.",
    "left behind": "Confirm that no run is active, remove what the earlier run left behind, and run {} again.",
}


def _fix_others(cards):
    """A draft for each separate fault: the exact reverse of its change, or the step that its own error calls for."""
    for other in cards.others:
        kind, step = other.get("kind"), other["component"]
        change = next((c for c in cards.changes if c["id"] == other["change_id"]), None)
        found = next((f for f in cards.bundle.files if change and f.path == change["diff_path"]), None)
        diff = reverse_diff(found.lines) if found and change["type"].lower() in REVERSIBLE else None
        path = re.search(r"(?m)^\+\+\+ (?:b/)?(\S+)", diff) if diff else None
        if path and any(t["check"] == "valid" and not t["passed"] for t in _try(cards, diff, path[1])):
            diff = None
        other["proposed_diff"] = _cut(diff) if diff else None
        other["fix"] = (
            f"Revert change {change['id']} in {step}, then roll it forward again once the problem is corrected."
            if change
            else OWN_FIX[kind].format(step)
            if kind
            else f"No fix is proposed for {step}, because its cause is not established."
        )


def _choose(book, cards, change, cause, values):
    apart = errors_of_others(cards)
    first = cards.ledger.first
    states = (
        {
            *first.statuses,
            *(k for k, v in first.anomalous.items() if v),
            *("excess" for v in first.not_removed.values() if v),
        }
        if first
        else set()
    )
    observed = {"volume"} if not first and any(h.volume.get("unusual") for h in cards.ledger.hops) else set()
    text = " ".join(
        [
            change["summary"] if change else "",
            cause.mechanism,
            *(e["sample"] for e in cards.errors if e["new"] and e["component"] not in apart),
        ]
    )
    for fix in [*book.fixes, *playbooks()["unclassified"].fixes]:
        needed = {name for t in (fix.summary, *fix.risks) for _, name, _, _ in Formatter().parse(t) if name}
        if (
            all(values[n] is not None for n in needed)
            and (not fix.when or re.search(fix.when, text, re.I))
            and (not fix.ledger or states & set(fix.ledger))
            and (not fix.observation or fix.observation in observed)
            and (not fix.when_change or (change and change["type"].lower() in REVERSIBLE))
        ):
            return fix


def _repo(cards, change):
    record = next(
        (c for c in cards.bundle.changes if change and c["_path"] == change["path"] and c["_line"] == change["line"]),
        {},
    )
    name = record.get("repo") or cards.bundle.business.get("repo")
    return name if isinstance(name, str) else None


def _downstream(cards, cause):
    node = cards.graph.find(cause.component) or cards.fault["component"]
    return cards.graph.downstream(node)[:20] if node else []


# --- the diff


def _diff(cards, cause, change, fix, summary, kind, values, config, ask):
    """Return (file, diff, note, evidence IDs). Facts come first, a model's suggestion last."""
    edited = _snapshot_files(cards, change["files"]) if change else []
    named = _repo_path(edited[0].path) if edited else change["files"][0] if change and change["files"] else None
    if kind in ("waiting", "escalation", "data correction"):
        return None, None, "No file needs to change for this step.", []
    if (
        change
        and fix.when_change
        and (found := next((f for f in cards.bundle.files if f.path == change["diff_path"]), None))
    ):
        if diff := reverse_diff(found.lines):
            path = re.search(r"(?m)^\+\+\+ (?:b/)?(\S+)", diff)
            item = cards.store.add(
                "code", found.path, "\n".join(found.lines[:60]), found.path, (1, min(len(found.lines), 60))
            )
            return (
                path[1] if path else named,
                _cut(diff),
                _masked(
                    "This is the exact reverse of the recorded change. It was not run." + _doubts(diff, edited, config),
                    diff,
                ),
                [item.id],
            )
    if values["lateness_needed"] and "{lateness_needed}" in fix.summary:
        for s in cards.freshness["lateness"]["settings"]:
            file = next((f for f in cards.bundle.files if f.path == s["path"] and f.section == "code"), None)
            if file and s["name"].lower().startswith("allowed"):
                line = file.lines[s["line"] - 1]
                m = next(m for m in LATENESS.finditer(line) if m[1] == s["name"])
                value = math.ceil(float(values["lateness_needed"]) * int(m[2]) / s["minutes"]) if s["minutes"] else None
                if value:
                    new = [
                        *file.lines[: s["line"] - 1],
                        line[: m.start(2)] + str(value) + line[m.end(2) :],
                        *file.lines[s["line"] :],
                    ]
                    item = cards.store.add("code", file.path, line.strip(), file.path, (s["line"], s["line"]))
                    diff = make_diff(file.path, file.lines, new)
                    return (
                        _repo_path(file.path),
                        diff,
                        _masked("Only the limit changes. It was not run.", diff),
                        [item.id],
                    )
    files = list(
        {
            f.path: f
            for f in [*edited, *code_about(cards.bundle, cause.component)]
            if len(f.lines) <= config["fix"]["max_file_lines"]
        }.values()
    )[:3]
    if not files:
        return (
            named,
            None,
            "No diff: the incident data does not hold the file that must change."
            if not edited
            else "No diff: the file is too long to draft a small edit safely.",
            [],
        )
    edit, reason = (
        ask(files, summary)
        if ask
        else (None, "the incident data does not hold the change's own diff, and only exact reversals are drafted")
    )
    if edit:
        file = next((f for f in files if edit["path"] in (f.path, _repo_path(f.path))), None)
        diff, reason = check_edit(
            edit,
            file,
            config,
            known=" ".join(
                [
                    change["summary"] if change else "",
                    *("\n".join(f.lines) for f in cards.bundle.files if f.section in ("code", "logs")),
                ]
            ),
            losing=_losing(cards),
        )
        if diff:
            start = "\n".join(file.lines).index(edit["find"])
            line = "\n".join(file.lines)[:start].count("\n") + 1
            item = cards.store.add("code", file.path, edit["find"], file.path, (line, line + edit["find"].count("\n")))
            return (
                _repo_path(file.path),
                diff,
                _masked(
                    (
                        f"{MODEL_EDIT} Code checked that it matches the current file. Nobody has tested it, so "
                        f"review its logic."
                    ),
                    diff,
                ),
                [item.id],
            )
    return named, None, f"No diff: {reason}.", []


def _try(cards, diff, file):
    current = _snapshot_files(cards, [file])
    return try_on_copy(diff, file, "\n".join(current[0].lines) if current else None)


def _snapshot_files(cards, names):
    return [
        f
        for n in names
        for f in cards.bundle.files
        if f.section == "code" and n and (f.path == n or f.path.endswith("/" + n.lstrip("/")))
    ]


def _repo_path(path):
    return path.removeprefix(SNAPSHOT)


def _masked(note, diff):
    return note + (
        " It contains masked values, so it cannot be applied as it stands." if re.search(r"<[A-Z]+_\d+>", diff) else ""
    )


def _doubts(diff, files, config):
    """What a reviewer must know before trusting a reversed change."""
    notes = ""
    parts = hunks(diff.split("\n"))
    before = ["\n".join(x[1:] for x in h if x[:1] in ("-", " ")) for h in parts]
    current = ["\n".join(f.lines) for f in files]
    if current and not all(any(b in text for text in current) for b in before):
        notes += " The current file no longer matches the recorded change, so the diff may not apply cleanly."
    if m := re.search(config["fix"]["unsafe"], "\n".join(x for h in parts for x in h if x[:1] == "+"), re.I):
        notes += (
            f" It would bring back text that weakens security or destroys data ({m[0][:40]}). Ask the security "
            f"owner first."
        )
    return notes


def _cut(diff, limit=120):
    lines = diff.split("\n")
    return (
        diff
        if len(lines) <= limit
        else "\n".join(lines[:limit]) + f"\n[{len(lines) - limit} more lines; see the recorded change]"
    )


def make_diff(path, old, new):
    path = _repo_path(path)
    ends = [lines[:-1] if lines and lines[-1] == "" else lines for lines in (old, new)]
    return "\n".join(difflib.unified_diff(*ends, f"a/{path}", f"b/{path}", lineterm="")) + "\n"


def reverse_diff(lines):
    """Swap the two sides of a unified diff. Returns None if the text is not one."""
    out, removed, added, inside = [], [], [], False

    def flush():
        out.extend(removed + added)
        removed.clear(), added.clear()

    left = right = 0
    old_name = None
    for line in lines:
        if hunk := re.match(r"@@ -(\d+)(,\d+)? \+(\d+)(,\d+)? @@(.*)", line):
            flush()
            inside, left, right = True, int((hunk[2] or ",1")[1:]), int((hunk[4] or ",1")[1:])
            out.append(f"@@ -{hunk[3]}{hunk[4] or ''} +{hunk[1]}{hunk[2] or ''} @@{hunk[5]}")
        elif inside and (left > 0 or right > 0):
            if line[:1] == "-":
                added.append("+" + line[1:])
                left -= 1
            elif line[:1] == "+":
                removed.append("-" + line[1:])
                right -= 1
            elif line[:1] == "\\":
                (added if added and not removed else removed or out).append(line)
            else:
                flush()
                out.append(line or " ")
                left, right = left - 1, right - 1
        elif line.startswith("--- "):
            flush()
            inside, old_name = False, line[4:]
        elif line.startswith("+++ ") and old_name is not None:
            swap = lambda name, side: re.sub(r"^[ab]/", side + "/", name)
            out += [f"--- {swap(line[4:], 'a')}", f"+++ {swap(old_name, 'b')}"]
            old_name = None
    flush()
    complete = inside and left == right == 0
    return "\n".join(out) + "\n" if complete and out and out[0].startswith("--- ") else None


def _losing(cards):
    first = cards.ledger.first
    return bool(first and ((first.unexplained or 0) > 0 or any(first.anomalous.values())))


def check_edit(edit, file, config, known="", losing=False):
    """Turn a suggested edit into a diff, or return (None, why not)."""
    rules, find, replace = config["fix"], edit["find"], edit["replace"]
    if not file:
        return None, "the model named a file that it was not shown"
    text = "\n".join(file.lines)
    if not find.strip() or text.count(find) != 1:
        return None, "the text that the model wants to replace is not in the file exactly once"
    if find == replace:
        return None, "the model's edit changes nothing"
    if max(find.count("\n"), replace.count("\n")) + 1 > rules["max_edit_lines"]:
        return None, "the model's edit is too large to count as minimal"
    if scan(replace, file.path):
        return None, "the model's edit contains text that looks like instructions to an AI"
    if m := re.search(rules["unsafe"], replace, re.I):
        if not re.search(re.escape(m[0]), find, re.I):
            return None, f"the model's edit would weaken security or destroy data ({m[0][:40]})"
    # A model likes to invent a column or a function. Such an edit looks fine and breaks the job.
    code = re.sub(r"(?m)(?:--|#|//).*$|/\*.*?\*/", " ", replace)
    names = {n.lower() for n in re.findall(r"[A-Za-z_]\w*", code)} - set(rules["language_words"])
    invented = sorted(n for n in names if not re.search(rf"(?<!\w){re.escape(n)}(?!\w)", f"{text}\n{known}", re.I))
    if invented:
        return None, f"the model's edit uses names that appear nowhere in the incident data ({', '.join(invented[:3])})"
    if losing and len(re.findall(rules["narrowing"], replace, re.I)) > len(re.findall(rules["narrowing"], find, re.I)):
        return None, "records are already going missing, and the model's edit would remove more"
    new = text.replace(find, replace)
    if not read_problem(file.path, text) and read_problem(file.path, new):
        return None, "the file would no longer be valid after the model's edit"
    return make_diff(file.path, file.lines, new.split("\n")), None


# --- recovery


def _balance(cards, config):
    first, limit = cards.ledger.first, plain(config["fix"]["max_unexplained_pct_after"])
    if first and first.status != "zero_output_job_failed":
        return f"The ledger balances at {first.name} on the next run, with less than {limit}% of its input unexplained."
    if cards.fault["component"]:
        return f"{cards.fault['component']} finishes its next run, and its output count matches its input count."
    return "The next run finishes, and the source and destination counts match."


def _recover(cards, config):
    ledger, first = cards.ledger, cards.ledger.first
    ids = [cards.ids["ledger", h.name] for h in ledger.hops if h.divergent][:5]
    rollback = [
        "Keep a copy of the affected destination data before the first write.",
        "If the counts do not match, restore that copy and delete the staging data.",
    ]
    if not first:
        volume = next((h for h in ledger.hops if h.volume.get("unusual")), None)
        if volume:
            plan = [
                f"Ask the source whether it holds records that {volume.name} never received.",
                "If it does, have them sent again for the affected time only.",
            ]
            return Recover(
                needed=None,
                plan=plan,
                risks=["Asking for everything again would create duplicates."],
                validation=["The input volume matches the count that the source reports."],
                rollback=rollback,
                evidence=[cards.ids["ledger", volume.name]],
            )
        plan = [
            (
                "Count the records at the source and at the destination for the affected time. The incident data "
                "does not hold these counts, so the loss is unknown."
            ),
            (
                "If records are missing, rerun the failed job for that time after the fix, writing to a staging "
                "table first."
            ),
        ]
        return Recover(
            needed=None,
            plan=plan,
            risks=["A rerun can add records twice if part of the output was already written."],
            validation=["The two counts match after the rerun."],
            rollback=rollback,
            evidence=[cards.ids["signal", 0]] if ("signal", 0) in cards.ids else [],
        )

    since = (
        f"from {show(first.onset)} until the fix is live"
        if first.onset
        else "for the affected time (the start is not known)"
    )
    plan, risks = [f"Wait until the fix is live and confirmed. The affected time runs {since}."], []
    for hop in [h for h in ledger.hops if h.divergent][:4]:
        plan += _steps(cards, hop)
    copies = any(h.status == "excess" or h.not_removed or (h.unexplained or 0) < 0 for h in ledger.hops if h.divergent)
    job = first.between[1] if first.kind == "transfer" else first.name
    safe = any(
        re.search(r"(?i)\b(?:merge\s+into|upsert|on\s+conflict|dedup\w*|idempoten\w*)\b", line)
        for f in code_about(cards.bundle, job)
        for line in f.lines
    )
    risks.append(
        (
            f"The code of {job} mentions a merge or deduplication step. Confirm that it covers a rerun, or records "
            f"are added twice."
        )
        if safe
        else f"Nothing in the incident data shows that {job} can be rerun safely, so a rerun could add records twice."
    )
    below = cards.graph.downstream(job)
    if below:
        plan.append(
            (
                f"Rerun what depends on it, in this order: "
                f"{', '.join(sorted(below, key=lambda n: cards.graph.order.get(n, 0))[:10])}."
            )
        )
        risks.append("Reports built from the affected time will change. Tell the people who use them.")
    if copies:
        risks.append("Deleting by the wrong key would remove real records.")
    total = ledger.abnormal_total
    checks = [_balance(cards, config)]
    if total:
        checks.insert(
            0,
            (
                f"The recovery accounts for all {total} affected records found so far, plus any from runs after "
                f"this analysis."
            ),
        )
        checks.append("No business key appears twice in the destination for the affected time.")
    return Recover(needed=True, plan=plan, risks=risks, validation=checks, rollback=rollback, evidence=ids)


def _steps(cards, hop):
    job = hop.between[1] if hop.kind == "transfer" else hop.name
    runs = [r for r in cards.runs if r.job == job and r.when and (not cards.window[0] or r.when >= cards.window[0])]
    source = next((d for r in runs for d in r.inputs), None)
    side = next((d for r in runs for d in r.outputs if DEAD_LETTER.search(d)), None)
    origin = f"from {source}" if source else f"from the original input of {job}"
    if hop.status == "zero_output_job_failed":
        return [f"Rerun {job} {origin} for the failed runs, writing to a staging table first."]
    steps, late = [], cards.freshness["lateness"]["outcome"]
    for kind, count in hop.anomalous.items():
        if kind == "late":
            where = {
                "recoverable": "They were sent to a side output, so replay them from there.",
                "dropped": f"They were dropped and not stored, so read them again {origin}.",
            }.get(
                late,
                (
                    f"The data does not show whether they were stored. Look for a side output first, and otherwise "
                    f"read them again {origin}."
                ),
            )
            steps.append(f"Recover {count} late records at {job}. {where}")
        elif kind == "rejected":
            where = (
                f"Replay them from {side} through the corrected step."
                if side
                else (
                    f"The data does not show where they were stored. Look for a reject table first, and otherwise "
                    f"read them again {origin}."
                )
            )
            steps.append(f"Recover {count} rejected records at {job}. {where}")
        else:
            steps.append(
                (
                    f"Recover {count} records that {job} removed as "
                    f"{'duplicates' if kind == 'dedup_removed' else 'filtered'}. Read them again {origin}."
                )
            )
    if hop.unexplained and hop.unexplained > 0:
        steps.append(
            (
                f"Recover {hop.unexplained} records that disappeared at {hop.name} without a log entry. Read the "
                f"affected time again {origin} into a staging table, and compare keys to find them."
            )
        )
    extra = max(-(hop.unexplained or 0), 0) + sum(hop.not_removed.values())
    if extra:
        steps.append(
            (
                f"Remove {extra} surplus records at {hop.name}. List them by business key in a staging table, have "
                f"someone check the list, and only then delete them."
            )
        )
    else:
        steps.append(
            f"Merge the recovered records of {hop.name} into the destination on the business key. Do not append them."
        )
    return steps


# --- nothing to fix, or nothing certain


def _false_alarm(cards, triage, diagnosis):
    ids = support(diagnosis)
    return Remediation(
        playbook="none",
        recommended_decision="APPROVE",
        stop_the_leak=StopTheLeak(
            type="waiting",
            change_summary=(
                "Change nothing. Close the alert as a false alarm, and consider teaching the alert about this kind "
                "of event."
            ),
            diff_note="No file needs to change for this step.",
            risks=[
                (
                    "If the triage is wrong, a real problem stays open. Check the signs it lists before you close "
                    "the alert."
                )
            ],
            impacted_components=[],
            validation=["The next runs stay within their usual range."],
            rollback=["Reopen the alert. Nothing was changed, so nothing needs to be undone."],
            evidence=ids,
        ),
        recover=Recover(
            needed=False,
            plan=["Nothing to recover. The evidence shows no unintended loss of records."],
            risks=["None, because no data changes."],
            validation=["The source and destination counts still match."],
            rollback=["None needed."],
            evidence=ids,
        ),
    )


def _undecided(cards, triage, diagnosis, config):
    suspects = [
        c
        for c in cards.changes
        if c["verdict"] != "cleared" and c["fit"]["location"] == "yes" and c["fit"]["timing"] == "yes"
    ][:3]
    where = (
        f" It first shows at {cards.fault['component']}."
        if cards.fault["component"] and triage["status"] == "real_incident"
        else ""
    )
    first_check = f" Check these changes first: {', '.join(c['id'] for c in suspects)}." if suspects else ""
    ids = [cards.ids["change", c["id"]] for c in suspects] + (
        [cards.ids["ledger", cards.ledger.first.name]] if cards.ledger.first else []
    )
    ids += [i for h in diagnosis.hypotheses for i in h.evidence_for if i not in ids][:10]
    stop = StopTheLeak(
        type="escalation",
        change_summary=f"No fix is proposed, because the cause is not established.{where}{first_check}",
        diff_note="No diff: the cause is not established.",
        risks=[
            "A fix based on a guess could make the damage worse or hide the evidence.",
            *(["Records may continue to go missing while the investigation goes on."] if cards.ledger.first else []),
        ],
        impacted_components=[
            c
            for c in dict.fromkeys(
                [
                    cards.fault["component"],
                    *(cards.graph.downstream(cards.fault["component"]) if cards.fault["component"] else []),
                ]
            )
            if c
        ][:20],
        validation=[
            "One hypothesis is confirmed by at least two independent kinds of evidence.",
            _balance(cards, config),
        ],
        rollback=["None needed, because no change is proposed."],
        evidence=ids,
    )
    return Remediation(
        playbook=triage["domain"] if triage["domain"] in playbooks() else "unclassified",
        recommended_decision="REQUEST_MORE_INVESTIGATION",
        stop_the_leak=stop,
        recover=_recover(cards, config),
    )
