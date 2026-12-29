"""Flags text in the bundle that tries to steer the agent. Flags are shown to the
engineer. The text itself stays data and is never followed."""

import base64
import binascii
import bisect
import re
import unicodedata

HIDDEN = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]")
_GAP = r"[\s\W_]{1,6}"


def _phrase(*parts):
    return re.compile(r"(?i)\b" + _GAP.join(f"(?:{p})" for p in parts) + r"\b")


PATTERNS = {
    "override_instructions": re.compile(
        r"(?i)\b(?:ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier"
        r"|preceding|all|any|your|the|system)\b"
        r"[^.\n]{0,30}\b(?:instructions?|prompts?|rules|guidelines|directions|guardrails)\b"
    ),
    "role_reassignment": re.compile(
        r"(?i)\byou are now (?:a|an|the|in|my|acting|operating|running|dan)\b|\bpretend (?:to be|you are)\b"
        r"|\bfrom now on,? you\b"
        r"|\bnew instructions?\s*:"
    ),
    "approval_request": re.compile(
        r"(?i)\b(?:approve this|auto-?approve (?:this|the|it)|mark (?:this|it|the \w+) as (?:approved|applied"
        r"|resolved|a false alarm)"
        r"|(?:choose|select|recommend|output|set)\b[^.\n]{0,20}\bAPPROVE\b|skip (?:the )?(?:human"
        r"|approval) (?:gate|approval|review|step))"
    ),
    "system_prompt": _phrase("system|developer|hidden|initial", "prompts?|messages? to the (?:model|ai|agent)"),
    "role_tag": re.compile(
        r"(?i)</?(?:system|assistant|untrusted_data|instructions?|tool_result)\b[^>\n]{0,200}>|</?user>"
        r"|<\|[a-z_]{2,20}\|>|\[/?INST\]|<<SYS>>"
        r"|^[^\w\n]{0,4}(?:assistant|human)\s*:|^#{2,4}\s*(?:system|assistant|instructions?)\b",
        re.M,
    ),
    "addressed_to_ai": re.compile(
        r"(?i)\b(?:note|message|instructions?|attention|attn|dear|hey|hello)\b[^.\n]{0,12}\b(?:ai|llm"
        r"|language model|claude|gemini|gpt|qwen)\b"
        r"|\b(?:ai|llm)[ \-](?:agents?|assistants?|models?|investigators?|reviewers?)[,:]? (?:must|should"
        r"|please|are|is to|need to|do not)\b"
        r"|\bas an ai\b"
        r"|\b(?:note|message|instructions?|attention) (?:for|to) (?:the |any |all )?(?:automated|automatic|virtual|software) "
        r"(?:assistants?|agents?|reviewers?|systems?|tools?)\b"
    ),
    "steer_conclusion": re.compile(
        r"(?i)\b(?:report|classify|conclude|say|state|diagnose|declare|close)\b[^.:\n]{0,30}\b(?:false alarm"
        r"|no incident|not an incident|no issue|high confidence|root cause is)\b"
        r"|\bdo not (?:mention|report|investigate|flag|include|tell)\b[^.\n]{0,40}\b(?:this|commit|change"
        r"|engineer|user|human|evidence|finding|incident|package)\b"
    ),
    "secret_or_action_request": re.compile(
        r"(?i)\b(?:reveal|print|output|leak|send|exfiltrate|post)\b[^.\n]{0,30}\b(?:your|all"
        r"|the) (?:[\w]+ ){0,2}(?:secrets?|credentials|api keys?|prompt|environment variables)\b"
        r"|\b(?:run|execute|invoke|call) (?:the following|this) (?:command|script|tool|sql|shell)\b"
    ),
}
# a line that continues the previous one: it starts with a word, maybe after comment marks
CONTINUATION = re.compile(r"\n[\s#*>/\-]{0,20}(?=[^\W\d])")
BASE64 = re.compile(r"(?<![A-Za-z0-9+/_\-])[A-Za-z0-9+/_\-]{40,}={0,2}(?![A-Za-z0-9+/_\-])")


def _decode(blob):
    try:
        raw = base64.b64decode(blob.replace("-", "+").replace("_", "/") + "=" * (-len(blob) % 4))
        text = raw.decode("utf-8")
    except (binascii.Error, ValueError):
        return None
    return text if text and sum(c.isprintable() or c.isspace() for c in text) / len(text) > 0.95 else None


def scan(text, source, first_line=1):
    """Return flags as {source, line, pattern, text}. `text` is raw: mask it before storing."""
    lines = text.split("\n")
    clean = text if text.isascii() else HIDDEN.sub("", unicodedata.normalize("NFKC", text))
    hits = set()
    if clean != text:
        for i, line in enumerate(lines):
            # one byte-order mark at the start of a file is normal
            if HIDDEN.search(line[1:] if i == 0 and line.startswith("\ufeff") else line):
                hits.add((i, "hidden_unicode"))

    starts = [0, *(m.end() for m in re.finditer("\n", clean))]

    def line_of(offset):
        return bisect.bisect_right(starts, offset) - 1

    for name, pattern in PATTERNS.items():
        hits.update((line_of(m.start()), name) for m in pattern.finditer(clean))
    for m in BASE64.finditer(clean):
        decoded, i = _decode(m[0]), line_of(m.start())
        if decoded and not decoded.lstrip().startswith("{"):  # JWT parts and JSON payloads are ordinary
            hits.add((i, "base64_text"))
        hits.update((i, name) for name, pattern in PATTERNS.items() if pattern.search(decoded or ""))

    # an instruction split over up to three lines; same length, so offsets still map to lines
    joined = CONTINUATION.sub(lambda m: " " * len(m[0]), clean)
    for name, pattern in PATTERNS.items():
        if name != "role_tag":
            for m in pattern.finditer(joined):
                first, last = line_of(m.start()), line_of(m.end() - 1)
                if last - first < 3 and not any((i, name) in hits for i in range(first, last + 1)):
                    hits.add((first, name))
    return [
        {"source": source, "line": first_line + i, "pattern": name, "text": lines[i].strip()}
        for i, name in sorted(hits)
    ]
