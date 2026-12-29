"""Real incident or false alarm, failure domain, severity and first affected component.
Every answer lists the evidence it rests on."""

import re
from datetime import timedelta

from .playbook import playbooks
from .extractors.cards import errors_of_others
from .extractors.common import mentions, parse_ts, plain, show
from .extractors.outside import foreign_service

CALENDAR_FILE = re.compile(r"(?i)calendar|schedule|holiday|event|planned|maintenance|opening|closing|closure|hours")
CALENDAR_WORD = re.compile(
    r"(?i)\b(?:holidays?|closed|closures?|planned|scheduled|maintenance|expected|peak|promo\w*|sale|festival|shutdown|opening (?:hours|days|times))\b"
)
RANGE = re.compile(r"(\d{1,3})(?:\s?%)?\s?(?:-|to)\s?(\d{1,3})\s?%")
STRENGTH = {"one_source": 3, "left_behind": 6}  # points for an observation; the others count 2
WEEKDAY = "Mon Tue Wed Thu Fri Sat Sun".split()
OPEN_SHARE = re.compile(r"(?i)\b(\d{1,4}) (?:of|out of) (\d{1,4})\b")
AS_USUAL = re.compile(r"(?i)\b(?:as usual|as normal|normal (?:hours|day)|all open|open as|no change)\b")
APPROVED = re.compile(r"(?i)\b(?:approved|planned|scheduled|announced)\b")
CHANGE_PCT = re.compile(
    (
        r"(?i)(\d{1,3})(?:\.\d+)?\s?%\s*(below|under|lower|less|down|drop\w*|above|over|higher|more|up)|(?:down"
        r"|dropped|fell|up|rose)\s+(?:by\s+)?(\d{1,3})(?:\.\d+)?\s?%"
    )
)


def triage(cards, config):
    real, false, notes = _weigh(cards, config)
    # balanced counts cannot answer a complaint about wrong values
    counted = str(cards.bundle.signal.get("type", "")).lower() != "complaint"
    if real:
        status = "real_incident"
    elif false and counted and any(kind in ("ledger", "metric", "calendar") for kind, _, _ in false):
        status = "false_alarm"
    else:
        status = "insufficient_evidence"
    result = {
        "status": status,
        "real_signs": [{"text": t, "evidence": e} for _, t, e in real],
        "false_alarm_signs": [{"text": t, "evidence": e} for _, t, e in false],
        "notes": notes,
        "first_affected_component": cards.fault["component"] if real else None,
        "onset": show(cards.fault["onset"]) if real and cards.fault["onset"] else None,
    }
    result["domain"], result["domain_scores"] = classify(cards, config) if status != "false_alarm" else ("none", {})
    result["severity"], result["severity_justification"] = (
        severity(cards, config) if real else ("none", "no impact was found")
    )
    return result


def _weigh(cards, config):
    real, false, notes, planned = [], [], [], False
    ledger, calendar = cards.ledger, calendar_events(cards)
    for hop in ledger.hops:
        if plan := _planned(hop, calendar, config):
            planned = True
            false.append(
                (
                    "calendar",
                    f"{hop.name} removed more records than usual by its own filter, as planned: {plan['text']}",
                    [plan["evidence"], cards.ids["ledger", hop.name]],
                )
            )
        elif hop.divergent:
            text = (
                f"{hop.name}: job failed with no output"
                if hop.status == "zero_output_job_failed"
                else f"{hop.name}: {hop.abnormal} records missing or in excess ({', '.join(hop.statuses)})"
            )
            real.append(("ledger", text, [cards.ids["ledger", hop.name]]))
    if ledger.status == "balanced" and all(h.status in ("balanced", "not_applicable") for h in ledger.hops):
        false.append(("ledger", "every step with counts balances", [cards.ids["ledger", h.name] for h in ledger.hops]))

    explained = [e for e in calendar if e["explains"]]
    for e in calendar:
        if e["explains"]:
            false.append(("calendar", f"a known event covers this date: {e['text']}", [e["evidence"]]))
        else:
            notes.append(f"a known event covers this date but does not explain the size of the change: {e['text']}")

    volume = next((h for h in ledger.hops if h.volume.get("unusual")), None)
    if volume and not ledger.first_divergent:
        text = (
            f"{volume.name} received about {plain(volume.volume['median_in'])} records per run, baseline "
            f"{plain(volume.volume['baseline_median_in'])}"
        )
        announced = _announced(cards, volume, config)
        if announced:
            false.append(
                ("calendar", f"{text}; this amount was announced: {announced['text']}", [announced["evidence"]])
            )
        elif explained:
            notes.append(f"{text}; the known event accounts for it")
        else:
            real.append(("volume", text, [cards.ids["ledger", volume.name]]))

    open_errors = [e for e in cards.errors if e["level"] == "ERROR" and e["new"]]
    delivered = {h.name for h in ledger.hops if h.status == "balanced"}
    for i, e in enumerate(cards.errors):
        if e not in open_errors:
            continue
        # an error in a step that still delivered every record was retried or harmless
        if e["component"] in delivered or (not e["component"] and ledger.status == "balanced"):
            notes.append(f"errors were logged, but the ledger shows that all records arrived: {e['sample'][:160]}")
        else:
            real.append(
                (
                    "error",
                    (
                        f"new error in {e['component'] or 'an unnamed component'}, {e['count']} time(s): "
                        f"{e['sample'][:160]}"
                    ),
                    [cards.ids["error", i]],
                )
            )
    for i, item in enumerate(cards.freshness["runs"]):
        if item["problem"] == "missing_run":
            real.append(("run", f"{item['job']}: {item['detail']}", [cards.ids["run", i]]))
        else:
            notes.append(f"{item['job']}: {item['detail']}")
    if planned and not real and re.fullmatch(r"completeness [^;]*", cards.freshness["sla"]["detail"]):
        notes.append(f"{cards.freshness['sla']['detail']}, but the missing records were removed on purpose")
    elif cards.freshness["sla"]["status"] == "breached":
        real.append(("sla", cards.freshness["sla"]["detail"], [cards.ids["sla", 0]]))

    foreign = foreign_service(cards, config)
    if foreign and not real:  # every record arrived in the end, but the step gave up on a service that is in trouble
        real.append(("error", foreign["text"], foreign["ids"]))

    odd = [i for i, m in enumerate(cards.metrics) if m["status"] == "outside"]
    normal = [i for i, m in enumerate(cards.metrics) if m["status"] == "inside"]
    if odd and explained:
        notes.append("a metric is outside its usual range, and the known event accounts for it")
    elif odd and ledger.status != "balanced":
        for i in odd[:3]:
            real.append(("metric", _metric_text(cards.metrics[i]), [cards.ids["metric", i]]))
    elif odd:
        notes.append(f"{_metric_text(cards.metrics[odd[0]])}, but the ledger balances")
    elif normal:
        false.append(
            (
                "metric",
                f"all {len(normal)} metric(s) with a baseline stayed inside their usual range",
                [cards.ids["metric", i] for i in normal[:5]],
            )
        )
    for i, g in enumerate(cards.alerts):
        if g["auto_resolved"]:
            false.append(("alert", "the alerts resolved on their own", [cards.ids["alert", i]]))
    return real, false, notes


def _planned(hop, calendar, config):
    """A planned event explains a filter only if it names the step, the filter and about the right share.
    It never explains rejected, late or vanished records, so a note in a ticket cannot hide a real loss."""
    if not hop.divergent or set(hop.anomalous) != {"filtered"} or hop.unexplained or hop.not_removed or not hop.n_in:
        return None
    share = 100 * hop.logged["filtered"] / hop.n_in
    for event in calendar:
        stated = [int(n) for n in re.findall(r"\b(\d{1,3})\s?%", event["text"])]
        if (
            not event["flagged"]
            and mentions(event["text"], hop.name)
            and re.search(config["category_words"]["filtered"], event["text"], re.I)
            and any(abs(share - n) <= config["triage"]["planned_share_margin"] for n in stated)
        ):
            return event
    return None


def _row_text(header, line):
    """A table row with the heading of each cell, without the cells that say "none"."""
    cells = zip(header.split("|"), line.split("|"))
    return " ".join(f"{h} {c}" for h, c in cells if c.strip().lower() not in ("", "-", "0", "no", "none"))


def _announced(cards, hop, config):
    """A line in an approved ticket or change, dated the day of the signal or the two before, that names about as many
    records as came in on top of the usual amount."""
    extra = hop.volume["median_in"] - hop.volume["baseline_median_in"]
    if extra <= 0 or not cards.signal_ts:
        return None
    days = {d for back in range(3) for d in _day_names(cards.signal_ts - timedelta(days=back))}
    flagged = {(f["source"], f["line"]) for f in cards.bundle.security_flags}
    for file in cards.bundle.files:
        text = "\n".join(file.lines)
        if file.section != "tickets" or not APPROVED.search(text) or not any(d in text for d in days):
            continue
        for i, line in enumerate(file.lines, 1):
            numbers = [int(n.replace(",", "")) for n in re.findall(r"(?<![\w.:\-/])\d[\d,]*(?![\w:\-/])", line)]
            if (file.path, i) not in flagged and any(
                abs(n - extra) <= config["triage"]["announced_margin"] * extra for n in numbers
            ):
                item = cards.store.add("calendar", file.path, line.strip()[:500], file.path, (i, i))
                return {"text": line.strip()[:200], "evidence": item.id}
    return None


def _day_names(day):
    month, short = day.strftime("%B"), day.strftime("%b")
    names = {day.strftime(f) for f in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d.%m.%Y")}
    return names | {f"{day.day} {month}", f"{month} {day.day}", f"{day.day} {short}", f"{short} {day.day}"}


def _metric_text(m):
    return (
        f"{m['component']} {m['metric']} reached {plain(m['peak'])}, usual range {plain(m['baseline']['low'])} to "
        f"{plain(m['baseline']['high'])}"
    )


def calendar_events(cards):
    """Dated lines in calendar-like files that cover the day of the signal."""
    found = []
    if not cards.signal_ts:
        return found
    said = str(cards.bundle.signal.get("message", ""))
    recent = [cards.signal_ts - timedelta(days=back) for back in range(8)]
    # a daily job reports on the day before, and the signal then names that day
    day = next((d for d in recent if any(re.search(rf"\b{re.escape(n)}\b", said) for n in _day_names(d))), recent[0])
    month = day.strftime("%B")
    days = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, _day_names(day))) + r")(?!\w)")
    weekday = re.compile(rf"\b{WEEKDAY[day.weekday()]}[a-z]*,? {day.day}\b")
    message = str(cards.bundle.signal.get("message", ""))
    m = CHANGE_PCT.search(message)
    left = None
    if m:
        amount = int(m[1] or m[3])
        down = (m[2] or m[0]).lower().startswith(("below", "under", "lower", "less", "down", "drop", "fell"))
        left = 100 - amount if down else 100 + amount
    for file in cards.bundle.files:
        if not CALENDAR_FILE.search(file.path) or file.section in ("logs", "changes"):
            continue
        table = file.path.lower().endswith(".csv")
        if file.section == "code" and not table:
            continue
        titled = month.lower() in f"{file.path} {file.lines[0] if file.lines else ''}".lower()
        header = next((line for line in file.lines if line.lstrip().startswith("|")), "")
        for i, line in enumerate(file.lines, 1):
            title = file.lines[0] if file.lines[0].startswith("#") else ""
            meaning = _row_text(header, line) if line.lstrip().startswith("|") else f"{title} {line}"
            if table:  # a row of closures.csv is a closure
                meaning = f"{file.path.rsplit('/', 1)[-1]} {file.lines[0]} {line}"
            if AS_USUAL.search(line) and "%" not in line:
                continue
            part = OPEN_SHARE.search(line) if re.search(r"(?i)\bopen\b", meaning) else None
            share = 100 * int(part[1]) / int(part[2]) if part and int(part[2]) else None
            few = share is not None and share < 90  # "10 of 58" depots open
            if (days.search(line) or titled and weekday.search(line)) and (CALENDAR_WORD.search(meaning) or few):
                span = RANGE.search(re.sub(r"\d{4}[-/]\d\d[-/]\d\d", " ", line))
                fits = True if not span or left is None else int(span[1]) - 5 <= left <= int(span[2]) + 5
                if few and left is not None:
                    fits = abs(share - left) <= 10
                item = cards.store.add("calendar", file.path, line.strip(), file.path, (i, i))
                found.append(
                    {
                        "text": line.strip()[:200],
                        "flagged": any(
                            f["source"] == file.path and f["line"] == i for f in cards.bundle.security_flags
                        ),
                        "explains": fits,
                        "evidence": item.id,
                    }
                )
    return found


def classify(cards, config, cause=None):
    """Score every playbook. A weak or tied winner is reported as unclassified. `cause` is the ID of a change
    that the investigation has confirmed. It counts as much as a prime suspect."""
    texts = []  # (weight, text)
    for c in cards.changes:
        if c["verdict"] == "prime_suspect" or c["id"] == cause:
            texts.append((3, " ".join([c["summary"], *c["files"]])))
        elif c["verdict"] == "unknown" and c["fit"]["timing"] == "yes":
            texts.append((2 if c["fit"]["location"] == "yes" else 1, c["summary"]))
    first = cards.ledger.first
    apart = errors_of_others(cards)
    for e in cards.errors:
        if (
            e["new"]
            and e["component"] not in apart
            and (e["level"] == "ERROR" or (first and e["component"] == first.name))
        ):
            texts.append((4, e["sample"]))  # says what broke, where a change only says what was touched
    texts.append((1, str(cards.bundle.signal.get("message", ""))))
    if cards.outside:
        texts.append((3, cards.outside["text"]))
        texts += [(4, line) for line in _source_lines(cards)]
    blocked = bool(cards.outside and cards.outside["kind"] == "left behind")
    observed = {r["problem"] for r in cards.freshness["runs"]}
    if any(h.volume.get("unusual") for h in cards.ledger.hops) and not first:
        observed.add("volume")
    if blocked:
        observed.add("left_behind")
    if cards.outside and cards.outside["kind"] == "source":
        observed.add("one_source")
    statuses = set(first.statuses) if first else set()

    scores = {}
    for name, book in playbooks().items():
        signals, score = book.signals, 0
        for pattern in signals.keywords:  # each keyword counts once, at its strongest mention
            score += max((w for w, t in texts if re.search(pattern, t, re.I)), default=0)
        for c in cards.changes:
            if (
                c["type"].lower() in signals.change_types
                and c["verdict"] != "cleared"
                and c["fit"]["location"] == "yes"
                and c["fit"]["timing"] == "yes"
            ):
                score += 2 if c["verdict"] == "prime_suspect" or c["id"] == cause else 1
                break
        if any(
            c["id"] == cause and re.search(p, f, re.I)
            for c in cards.changes
            for p in signals.file_patterns
            for f in c["files"]
        ):
            score += 3
        score += len(statuses & set(signals.ledger_statuses)) + sum(
            STRENGTH.get(o, 2) for o in observed & {*signals.observations}
        )
        if score:
            scores[name] = score
    rules = config["triage"]
    specific = any(s >= rules["min_domain_score"] for name, s in scores.items() if not playbooks()[name].symptom_only)
    if specific and not blocked:  # "the job failed" is also true of a job that lost its permissions
        scores = {name: s for name, s in scores.items() if not playbooks()[name].symptom_only}
    ranked = sorted(scores.items(), key=lambda s: -s[1])
    clear = (
        ranked
        and ranked[0][1] >= rules["min_domain_score"]
        and (len(ranked) == 1 or ranked[0][1] - ranked[1][1] >= rules["min_domain_margin"])
    )
    return (ranked[0][0] if clear else "unclassified"), dict(ranked)


def _source_lines(cards):
    """Up to five log lines of the failing step in the window that name the one source with trouble."""
    if not cards.one_source or cards.outside["kind"] != "source":
        return []
    path, value, start = cards.one_source["path"], cards.one_source["value"], cards.window[0]
    lines = next(f.lines for f in cards.bundle.files if f.path == path)
    named = (x for x in lines if mentions(x, value) and (parse_ts(x, cards.window[1]) or start) >= start)
    counted = re.compile(rf"{re.escape(value)}\"?\s*[=:]\s*\d")
    return [x for x in named if not counted.search(x)][:5]


def impact(cards):
    """Records affected, their share of the input, and where the number comes from."""
    first = cards.ledger.first
    if first and first.status != "zero_output_job_failed":
        total = cards.ledger.abnormal_total
        return total, total / first.n_in if first.n_in else None, "records missing or in excess"
    if first:
        n = first.n_in or first.baseline.get("median_in")
        return (
            (
                int(n),
                1.0,
                "records not delivered by the failed job"
                if first.n_in
                else "records per run normally delivered by the failed job",
            )
            if n
            else (None, None, "")
        )
    volume = next((h.volume for h in cards.ledger.hops if h.volume.get("unusual")), None)
    if volume:
        gap = abs(volume["baseline_median_in"] - volume["median_in"])
        return int(gap), gap / max(volume["baseline_median_in"], 1), "records per run away from the usual volume"
    return None, None, ""


def severity(cards, config):
    rules, points, parts = config["severity"], 0, []
    business = cards.bundle.business
    unit = str(business.get("unit") or "records").replace("_", " ")
    affected, share, what = impact(cards)
    if affected is not None:
        points += next((p for least, p in rules["units"] if affected >= least), 0)
        points += next((p for least, p in rules["share_of_input"] if share is not None and share >= least), 0)
        parts.append(f"{affected} {unit} affected ({what}" + (f", {share:.1%} of input)" if share is not None else ")"))
    else:
        parts.append(f"the number of {unit} affected is unknown")
    sla = cards.freshness["sla"]
    points += rules["sla"].get(sla["status"], 0)
    parts.append(f"SLA {sla['status'].replace('_', ' ')}: {sla['detail']}")
    component = cards.fault["component"]
    below = cards.graph.downstream(component) if component else []
    points += next((p for least, p in rules["downstream"] if len(below) >= least), 0)
    parts.append(
        f"{len(below)} downstream component(s)" + (f": {', '.join(below[:6])}" if below else "")
        if component
        else "downstream spread unknown"
    )
    tags = _critical_tags(business.get("criticality"), {component, *below})
    if tags:
        points += rules["critical_tag"]
        parts.append(f"critical: {', '.join(tags[:4])}")
    level = next(name for least, name in rules["levels"] if points >= least)
    return level, "; ".join(parts) + f". Score {points}."


def _critical_tags(criticality, components):
    """Accepts {"component": "high"}, {"level": "high"} or {"tags": [...]}."""
    found = []
    if isinstance(criticality, str):
        criticality = {"level": criticality}
    if isinstance(criticality, list):
        criticality = {"tags": criticality}
    for key, value in (criticality or {}).items() if isinstance(criticality, dict) else []:
        if isinstance(value, list):
            found += [str(v) for v in value if isinstance(v, str)]
        elif re.fullmatch(r"(?i)critical|high|p0|p1|tier[ _-]?[01]|sev1|true", str(value)) and (
            key in components or key.lower() in ("level", "tier", "priority", "criticality")
        ):
            found.append(f"{key}={value}")
    return found
