"""The investigation. A model picks tools and proposes a diagnosis; code checks it and can send it back.
Without a usable answer, the rule-based diagnosis goes through the same checks."""

import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from string import Template

from pydantic import ValidationError

from .. import remediate
from ..playbook import playbooks
from ..tools.proxy import ToolProxy
from ..triage import classify
from ..verify import claims, guards
from ..verify.confidence import rate
from . import judge, rules
from .diagnosis import parse, schema
from .llm import LLMError
from .tools import Toolkit

PROMPTS = Path(__file__).parent.parent / "prompts"
CHARS_PER_TOKEN = 3


@dataclass
class Outcome:
    diagnosis: object
    confidence: dict
    remediation: object
    decided_by: str  # "model" or "rules"
    guard_results: list
    removed_claims: list
    loopbacks: list = field(default_factory=list)
    open_questions: list = field(default_factory=list)
    model_note: str = ""  # why the model's answer was not used
    usage: dict = field(default_factory=dict)
    prompt_versions: dict = field(default_factory=dict)
    attempted_writes: list = field(default_factory=list)


def prompt(name, **values):
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8").split("\n", 1)[1].strip()
    return Template(text).substitute(values) if values else text


def prompt_versions():
    return {
        p.stem: re.match(r"<!-- version: (\S+) -->", p.read_text(encoding="utf-8"))[1]
        for p in sorted(PROMPTS.glob("*.md"))
    }


def untrusted(source, text):
    """Wrap data from the incident. Text inside it cannot close the wrapper."""
    text = re.sub(r"(?i)<(?=\s*/?\s*untrusted_data)", "(", text)
    return f'<untrusted_data source="{re.sub(chr(34), "", source)}">\n{text}\n</untrusted_data>'


def investigate(cards, triage, llm, trace, config, quick=False):
    run = _Run(cards, triage, llm, trace, config)
    started = time.monotonic()
    judged = None
    if llm and quick:
        answer, (judged, note) = None, run.judge()
    else:
        answer, note = run.ask() if llm else (None, "the model is switched off")
    decided_by = "model" if answer else "rules and model" if judged else "rules"
    if not answer:
        trace.log("rules_used", reason=note)
        original = rules.diagnose(cards, triage, config)
        run.track(original)
        diagnosis, removed = claims.check(original, cards.store)
        results = guards.check(diagnosis, original, removed, cards, triage, {})
        if not all(g["passed"] for g in results):  # the rules are held to the same standard as the model
            diagnosis.root_cause = None
            for h in diagnosis.confirmed:
                h.status = "open"
        answer = diagnosis, removed, results
    diagnosis, removed, results = answer
    confidence = rate(diagnosis, cards, results, config)
    trace.log(
        "diagnosis",
        decided_by=decided_by,
        confidence=confidence["level"],
        abstain=confidence["abstain"],
        rule_trace=confidence["rule_trace"],
        guards=results,
        removed_claims=removed,
    )
    book = playbooks().get(triage["domain"])
    if diagnosis.root_cause and (triage["domain"] == "unclassified" or book and book.symptom_only):
        # a confirmed cause can say more than the first look did
        triage["domain"], triage["domain_scores"] = classify(cards, config, diagnosis.root_cause.change_id)
        trace.log("reclassified", domain=triage["domain"], scores=triage["domain_scores"])
    remediation = remediate.draft(
        cards,
        triage,
        diagnosis,
        confidence,
        config,
        (lambda files, summary: run.draft_edit(files, summary, diagnosis))
        if decided_by == "model" and config["fix"]["model_edits"]
        else None,
    )
    trace.log("remediation", **remediation.model_dump())
    usage = {
        "llm_calls": run.llm_calls,
        "tool_calls": run.proxy.calls,
        "tokens_in": run.tokens_in,
        "tokens_out": run.tokens_out,
        "agent_seconds": round(time.monotonic() - started, 1),
    }
    return Outcome(
        diagnosis,
        confidence,
        remediation,
        decided_by,
        results,
        removed,
        run.loopbacks,
        run.open_questions(diagnosis, confidence),
        "" if decided_by == "model" else note,
        usage,
        prompt_versions() if llm else {},
        run.proxy.attempted_writes,
    )


class _Run:
    def __init__(self, cards, triage, llm, trace, config):
        self.cards, self.triage, self.llm, self.trace, self.config = cards, triage, llm, trace, config
        self.budget, self.masker = config["agent"], cards.bundle.masker
        self.toolkit = Toolkit(cards)
        self.proxy = ToolProxy(self.toolkit.functions(), trace)
        self.deadline = time.monotonic() + self.budget["max_seconds"]
        self.llm_calls = self.tokens_in = self.tokens_out = 0
        self.loopbacks, self.statuses, self.asked, self.messages, self.sent = [], {}, set(), [], 0

    # --- one question for each open change

    def judge(self):
        """Return (the ID of the change that the model connected to the fault or None, a note)."""
        if self.triage["status"] != "real_incident":
            return None, "the rules settled it without the model"

        def ask(facts):
            wrapped = {k: untrusted(k, v) for k, v in facts.items()}
            self.messages, self.sent = [{"role": "user", "content": prompt("judge", **wrapped)}], 0
            return self._chat(None, judge.SCHEMA).text

        try:
            return judge.judge(ask, self.cards, self.config)
        except LLMError as error:
            self.trace.log("llm_error", error=str(error))
            return None, f"the model could not be used: {error}"

    # --- the conversation

    def ask(self):
        """Return ((diagnosis, removed claims, guard results), "") or (None, why there is no usable answer)."""
        self.messages = [{"role": "system", "content": prompt("system")}, {"role": "user", "content": self._start()}]
        invalid = repeats = 0
        finishing = constrained = False
        while True:
            if stop := self._over_budget():
                return None, stop
            if not finishing and (self._nearly_over() or repeats >= 2):
                finishing = True
                self.messages.append({"role": "user", "content": prompt("finish")})
            try:
                reply = self._chat(
                    None if finishing or constrained else self.toolkit.schemas(),
                    schema() if finishing or constrained else None,
                )
            except LLMError as error:
                self.trace.log("llm_error", error=str(error))
                return None, f"the model could not be used: {error}"
            if reply.calls and not finishing:
                constrained = False
                self.messages.append({"role": "assistant", "content": reply.text, "calls": reply.calls})
                fresh = [self._tool(call) for call in reply.calls]  # a list, so that every call gets a result
                repeats = 0 if any(fresh) else repeats + 1
                if left := self.toolkit.unopened():  # saying it now is cheaper than rejecting a finished answer
                    self.messages[-1]["content"] += "\nNot read yet: " + "; ".join(
                        f"{k} ({', '.join(ids)})" for k, ids in left.items()
                    )
                continue
            self.messages.append({"role": "assistant", "content": reply.text or "(empty)"})
            try:
                original = parse(reply.text)
            except (ValueError, ValidationError) as error:
                invalid += 1
                problem = _explain(error)
                self.trace.log("invalid_answer", attempt=invalid, problem=problem)
                if invalid > 1:
                    return None, f"the model gave two invalid answers: {problem}"
                constrained = True
                self.messages.append({"role": "user", "content": prompt("invalid", problem=problem)})
                continue
            constrained = False
            self._resolve_change(original)
            self.track(original)
            diagnosis, removed = claims.check(original, self.cards.store)
            results = guards.check(diagnosis, original, removed, self.cards, self.triage, self.toolkit.unopened())
            self._what_changed(original)
            failures = [g for g in results if not g["passed"]]
            if not failures:
                return (diagnosis, removed, results), ""
            reason = "; ".join(f"{g['guard']}: {g['detail']}" for g in failures)
            if len(self.loopbacks) >= self.budget["max_loopbacks"] or finishing:
                return None, f"the model's answer did not pass the checks. {reason}"
            self.loopbacks.append({"step": self.llm_calls, "reason": reason, "what_changed": None, "_before": original})
            self.trace.log("loopback", step_in_run=self.llm_calls, reason=reason)
            self.messages.append(
                {
                    "role": "user",
                    "content": prompt(
                        "loopback",
                        problems=untrusted("checks", "\n".join(f"- {g['guard']}: {g['detail']}" for g in failures)),
                    ),
                }
            )

    def _resolve_change(self, diagnosis):
        """A model may name a change by its evidence ID. That points to exactly one change, so accept it."""
        by_evidence = {self.cards.ids["change", c["id"]]: c["id"] for c in self.cards.changes}
        if diagnosis.root_cause and diagnosis.root_cause.change_id in by_evidence:
            diagnosis.root_cause.change_id = by_evidence[diagnosis.root_cause.change_id]

    def _start(self):
        cards, bundle = self.cards, self.cards.bundle
        previews = "\n".join(f"{e.id}: {' '.join(e.excerpt_masked.split())[:200]}" for e in cards.store.list()[:60])
        book = playbooks().get(self.triage["domain"], playbooks()["unclassified"])
        keep = (
            "status",
            "real_signs",
            "false_alarm_signs",
            "notes",
            "first_affected_component",
            "onset",
            "domain",
            "severity",
        )
        return prompt(
            "start",
            triage=untrusted("triage", json.dumps({k: self.triage[k] for k in keep}, ensure_ascii=False)[:4000]),
            cards=untrusted("evidence", previews),
            files=untrusted("file list", ", ".join(f.path for f in bundle.files[:60])),
            checklist="\n".join(f"- {q}" for q in book.checklist),
            gaps=untrusted("gaps", "; ".join(bundle.gaps[:15]) or "none"),
            llm_calls=self.budget["max_llm_calls"],
            tool_calls=self.budget["max_tool_calls"],
            kinds=", ".join(self.toolkit.required),
        )

    def _chat(self, tools, answer_schema):
        self._fit()
        messages = [
            {**m, "content": self.masker.mask(m["content"])} for m in self.messages
        ]  # last line of defence before text leaves
        self.trace.log(
            "llm_request",
            call=self.llm_calls + 1,
            provider=self.llm.name,
            model=self.llm.model,
            tools=bool(tools),
            new_messages=messages[self.sent :],
        )
        self.sent = len(messages) + 1  # the reply itself is logged separately
        begun = time.monotonic()
        self.llm_calls += 1
        reply = self.llm.chat(messages, tools, answer_schema, self.deadline)
        reply.text = self.masker.mask(reply.text)
        reply.calls = list(
            {json.dumps([c["name"], c["args"]], sort_keys=True, default=str): c for c in reversed(reply.calls)}.values()
        )[::-1][: self.config["llm"]["max_calls_per_turn"]]
        reply.calls = [
            {**c, "name": self.masker.mask(c["name"]), "args": self.masker.mask_obj(c["args"])} for c in reply.calls
        ]
        self.tokens_in += reply.tokens_in
        self.tokens_out += reply.tokens_out
        self.trace.log(
            "llm_reply",
            call=self.llm_calls,
            provider=self.llm.name,
            model=self.llm.model,
            text=reply.text,
            calls=reply.calls,
            tokens_in=reply.tokens_in,
            tokens_out=reply.tokens_out,
            seconds=round(time.monotonic() - begun, 1),
        )
        return reply

    def _tool(self, call):
        """Run one call and add its result. Returns False if it was a repeat."""
        key = json.dumps([call["name"], call["args"]], sort_keys=True, default=str)
        fresh = key not in self.asked
        if self.proxy.calls >= self.budget["max_tool_calls"]:
            fresh, result = False, {"ok": False, "error": "The tool budget is used up. Give your answer."}
        elif not fresh:
            result = {
                "ok": False,
                "error": "You already made this call. Use the earlier result or ask for something else.",
            }
        else:
            self.asked.add(key)
            result = self.proxy.call(call["name"], call["args"])
        text, limit = (
            json.dumps(result.get("result", result), ensure_ascii=False, default=str),
            self.budget["max_tool_result_chars"],
        )
        if len(text) > limit:
            text = text[:limit] + " ... [cut, ask for a smaller part]"
        self.messages.append(
            {"role": "tool", "id": call["id"], "name": call["name"], "content": untrusted(call["name"], text)}
        )
        return fresh

    def draft_edit(self, files, summary, diagnosis):
        """Ask once for a small edit. Returns (edit, None) or (None, why there is none)."""
        if self._over_budget() or self.deadline - time.monotonic() < 30:
            return None, "the budget was used up before a fix could be drafted"
        shown = "\n".join(untrusted(f.path, "\n".join(f.lines)) for f in files)
        cause = diagnosis.root_cause
        text = prompt(
            "fix",
            cause=untrusted("root cause", f"{cause.component}: {cause.mechanism}"),
            summary=untrusted("planned fix", summary),
            files=shown,
            facts=untrusted(
                "evidence",
                "\n".join(self.cards.store.get(i).excerpt_masked[:600] for i in claims.support(diagnosis)[:6]),
            ),
        )
        self.messages, self.sent = [{"role": "user", "content": text}], 0
        fields = ("path", "find", "replace")
        try:
            reply = self._chat(
                None,
                {"type": "object", "properties": {k: {"type": "string"} for k in fields}, "required": list(fields)},
            )
            edit = json.JSONDecoder().raw_decode(reply.text[max(reply.text.find("{"), 0) :])[0]
        except LLMError as error:
            self.trace.log("llm_error", error=str(error))
            return None, "the model could not be reached to draft one"
        except (ValueError, RecursionError):
            return None, "the model did not give a usable edit"
        if not isinstance(edit, dict) or not all(isinstance(edit.get(k), str) for k in fields):
            return None, "the model did not give a usable edit"
        return (edit, None) if edit["find"] else (None, "the model sees no edit in the files that were provided")

    # --- budget

    def _size(self):
        return (
            sum(len(m["content"]) + len(json.dumps(m.get("calls", []), default=str)) for m in self.messages) + 6000
        ) // CHARS_PER_TOKEN

    def _room(self):
        return int(self.llm.context * 0.95) - self.config["llm"]["max_output_tokens"] if self.llm.context else 10**9

    def _fit(self):
        """Drop the oldest tool results when the conversation no longer fits the model."""
        for m in self.messages:
            if self._size() <= self._room():
                return
            if m["role"] == "tool":
                m["content"] = "(removed to save space; the evidence IDs are still valid)"

    def _over_budget(self):
        if self.llm_calls >= self.budget["max_llm_calls"]:
            return "the budget for model calls is used up"
        if self.tokens_in + self.tokens_out >= self.budget["max_total_tokens"]:
            return "the token budget is used up"
        if time.monotonic() >= self.deadline:
            return "the time budget is used up"

    def _nearly_over(self):
        used = self.tokens_in + self.tokens_out
        return (
            self.llm_calls >= self.budget["max_llm_calls"] - 2
            or used >= 0.85 * self.budget["max_total_tokens"]
            or self.deadline - time.monotonic() < 0.25 * self.budget["max_seconds"]
            or self.proxy.calls >= self.budget["max_tool_calls"]
        )

    # --- the story of the investigation

    def track(self, diagnosis):
        """Log every hypothesis when it first appears and when it is settled."""
        for h in diagnosis.hypotheses:
            before = self.statuses.get(h.id)
            if before is None:
                self.trace.log("hypothesis_opened", id=h.id, statement=h.statement)
            if h.status != "open" and h.status != before:
                self.trace.log(
                    "hypothesis_closed",
                    id=h.id,
                    status=h.status,
                    evidence_for=h.evidence_for,
                    evidence_against=h.evidence_against,
                )
            self.statuses[h.id] = h.status

    def _what_changed(self, now):
        """Work out what the last loopback changed, from the two answers themselves."""
        if self.loopbacks and self.loopbacks[-1]["what_changed"] is None:
            before = self.loopbacks[-1].pop("_before")
            parts = []
            a, b = ((d.root_cause.component, d.root_cause.change_id) if d.root_cause else None for d in (before, now))
            if a != b:
                parts.append(f"root cause: {_cause(a)} became {_cause(b)}")
            old = {h.id: h.status for h in before.hypotheses}
            parts += [
                f"{h.id}: {old.get(h.id, 'new')} became {h.status}" for h in now.hypotheses if old.get(h.id) != h.status
            ]
            self.loopbacks[-1]["what_changed"] = "; ".join(parts) or "the conclusion stayed the same"

    def open_questions(self, diagnosis, confidence):
        for item in self.loopbacks:
            item.pop("_before", None)
            item["what_changed"] = item["what_changed"] or "the model gave no further answer"
        questions = [f"Not settled: {h.statement}" for h in diagnosis.hypotheses if h.status == "open"]
        if confidence["unexplained_pct"] > self.config["confidence"]["max_unexplained_pct_for_high"]:
            questions.append(f"{confidence['unexplained_pct']:g}% of the affected records have no explanation yet.")
        return questions + [f"Missing data: {g}" for g in self.cards.bundle.gaps[:15]]


def _cause(value):
    return "none" if value is None else value[0] + (f" (change {value[1]})" if value[1] else "")


def _explain(error):
    if isinstance(error, ValidationError):
        return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'answer'}: {e['msg']}" for e in error.errors()[:5])
    return str(error)[:300]
