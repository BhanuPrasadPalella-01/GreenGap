"""Runs one incident from start to finish and writes the results to out/<incident_id>/."""
import json
import time
from pathlib import Path

from . import __version__
from .agent.llm import LLMError, make_client
from .agent.loop import investigate
from .bundle.loader import load
from .config import settings
from .extractors.cards import build_cards
from .security.readonly import hash_bundle
from .trace import Trace
from .triage import triage


def run_incident(folder, out="out", provider=None, replay_from=None, config=None):
    config, started = config or settings(), time.monotonic()
    provider = "replay" if replay_from else provider or config["agent"]["provider"]
    llm, problem = None, None
    try:
        llm = make_client(provider, config["llm"], replay_from)
    except LLMError as error:
        if provider == "replay":
            raise
        problem = str(error)

    bundle = load(folder)
    if provider == "replay" and llm.bundle_hash != bundle.hash_before:
        raise LLMError("the recording belongs to a different version of this incident")
    target = Path(out) / bundle.incident_id / ("replay" if provider == "replay" else "")      # a replay never overwrites its recording
    trace = Trace(bundle.masker, target)
    trace.log("run_start", incident_id=bundle.incident_id, bundle_hash=bundle.hash_before, provider=provider, model=llm.model if llm else None, version=__version__)
    if problem:
        trace.log("llm_error", error=problem)
    cards = build_cards(bundle, config)
    verdict = triage(cards, config)
    trace.log("triage", **verdict)
    outcome = investigate(cards, verdict, llm, trace, config)
    if problem:
        outcome.model_note = f"the model could not be used: {problem}"
    after = hash_bundle(folder)

    usage = {**outcome.usage, "wall_clock_s": round(time.monotonic() - started, 1)}
    mode = "replay" if provider == "replay" else "live" if llm else "no_llm"
    result = bundle.masker.mask_obj(json.loads(json.dumps({
        "incident_id": bundle.incident_id,
        "run": {"mode": mode, "provider": provider, "model": llm.model if llm else None, "temperature": config["llm"]["temperature"], "seed": _setting(config, provider, "seed"),
                "reasoning_effort": _setting(config, provider, "reasoning_effort"), "prompt_versions": outcome.prompt_versions, "decided_by": outcome.decided_by, "note": outcome.model_note,
                "provider_switches": llm.switches if llm else [], "recorded": getattr(llm, "recorded", None)},
        "triage": verdict,
        "diagnosis": {**outcome.diagnosis.model_dump(by_alias=True), "confidence": outcome.confidence["level"], "status": "insufficient_evidence" if outcome.confidence["abstain"] else "confirmed",
                      "independent_sources": outcome.confidence["sources"], "unexplained_pct": outcome.confidence["unexplained_pct"], "confidence_rule_trace": outcome.confidence["rule_trace"],
                      "open_questions": outcome.open_questions},
        "remediation": outcome.remediation.model_dump(),
        "loopbacks": outcome.loopbacks, "guard_results": outcome.guard_results, "removed_claims": outcome.removed_claims,
        "ledger": cards.ledger.to_dict(), "security_flags": bundle.security_flags, "masking_summary": bundle.masker.summary(),
        "readonly_proof": {"bundle_hash_before": bundle.hash_before, "bundle_hash_after": after, "unchanged": after == bundle.hash_before, "attempted_writes": outcome.attempted_writes},
        "usage": usage, "evidence": [e.model_dump() for e in cards.store.list()]}, default=str)))
    trace.log("run_end", usage=usage, bundle_hash=after, unchanged=after == bundle.hash_before)
    for name, data in (("diagnosis.json", result), ("usage.json", {"provider": provider, "model": result["run"]["model"], "mode": mode, **usage})):
        (target / name).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def _setting(config, provider, key):
    return config["llm"]["providers"].get(provider, {}).get(key)


def find_incidents(path):
    """A folder is one incident if it holds files of its own; otherwise each folder in it is one."""
    path = Path(path)
    if not path.is_dir():
        raise NotADirectoryError(f"no such folder: {path}")
    if any(p.is_file() and not p.name.startswith(".") and p.suffix.lower() != ".md" for p in path.iterdir()):
        return [path]
    return sorted(p for p in path.iterdir() if p.is_dir() and not p.name.startswith(".")) or [path]
