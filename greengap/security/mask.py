"""Masks secrets and personal data with stable placeholders such as <SECRET_1>.

The same value always gets the same placeholder, so joins across files still work.
The original values stay in memory only and are never written anywhere.
"""

import math
import re
from collections import Counter

PLACEHOLDER = re.compile(r"<(?:SECRET|EMAIL|PHONE|NAME|ADDRESS|CARD)_\d+>")
# "token: expired" is evidence about a credential, not the credential
STATUS_WORDS = {
    "expired",
    "expires",
    "missing",
    "invalid",
    "revoked",
    "rotated",
    "denied",
    "rejected",
    "required",
    "failed",
    "not",
    "was",
    "is",
    "has",
    "signature",
    "refresh",
    "unauthorized",
    "mismatch",
    "malformed",
    "disabled",
    "unknown",
    "empty",
}
LITERALS = {"", "null", "none", "true", "false", "nil", "undefined", "***", "redacted"}

PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----.{0,8000}?-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----(?:[\s\\nr]*[A-Za-z0-9+/=]{16,})*",
    re.S,
)
URL_CREDENTIALS = re.compile(r"(?<=://)[^\s/@\"'<>]*:[^\s/\"'<>]*(?=@[\w.\-\[])")
AUTH_HEADER = re.compile(r"(?i)\b(?:bearer|basic)\s+([A-Za-z0-9._~+/=\-]{8,})")
KNOWN_TOKEN = re.compile(
    r"\b(?:(?:AKIA|ASIA)[A-Z0-9]{16}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w\-]{16,}"
    r"|(?:sk|gsk|pk|rk)[-_][A-Za-z0-9_\-]{16,}|hf_[A-Za-z0-9]{20,}"
    r"|AIza[\w\-]{30,}|ya29\.[\w\-]{16,}|xox[abprs]-[\w\-]{10,}"
    r"|eyJ[\w\-]{8,}\.[\w\-]{4,}(?:\.[\w\-]*)?)"
)

SECRET_WORD = (
    r"password|passwd|passphrase|pwd|secret|token|credentials?|api[_\-]?key|access[_\-]?key(?:[_\-]?id)?"
    r"|secret[_\-]?(?:access[_\-]?)?key|private[_\-]?key|client[_\-]?secret|connection[_\-]?string"
    r"|account[_\-]?key|auth[_\-]?key|x[_\-]goog[_\-]signature"
)
NAME_WORD = (
    r"author|committer|full[_\-]?name|first[_\-]?name|last[_\-]?name|customer[_\-]?name|contact[_\-]?name"
    r"|driver[_\-]?name|courier[_\-]?name|recipient(?:[_\-]?name)?|consignee|shipper[_\-]?name|sender[_\-]?name"
    r"|employee[_\-]?name|assignee|reporter|approved[_\-]?by|created[_\-]?by|updated[_\-]?by"
)
PHONE_WORD = (
    r"phone(?:[_\-]?(?:no|number))?|mobile(?:[_\-]?(?:no|number))?|telephone|tel|cell|whatsapp|contact[_\-]?(?:no"
    r"|number)"
)
ADDRESS_WORD = r"(?:street|delivery|shipping|home|billing|postal)[_\-]?address|address[_\-]?line[_\-]?\d?"

SEP = r"(\\?[\"']?\s*(?:=>|:=|[=:])\s*)"
QUOTED = r"\\?\"((?:[^\"\\\n]|\\[^\"])*)\\?\"|'([^'\n]*)'"
# no word boundary in front: dbPassword, DB_PASSWORD and x-api-key count too
SECRET_FIELD = re.compile(rf"(?i)({SECRET_WORD}){SEP}(?:{QUOTED}|([^\s,;&\"'<>)}}\]]+))")
PHRASE_FIELD = re.compile(r"(?i)\b(?:password|passphrase|passwd)\s*:[ \t]+(?![\"'<])([^\n=:,;\"']+)$", re.M)
NAME_FIELD = re.compile(
    rf"(?i:(?<![A-Za-z])(?:{NAME_WORD}){SEP})(?:{QUOTED}|([A-Za-z][\w.'\-]*(?: [A-Z][\w.'\-]*){{0,3}}))"
)
ADDRESS_FIELD = re.compile(rf"(?i:(?<![A-Za-z])(?:{ADDRESS_WORD}){SEP})(?:{QUOTED}|([^\n;|]+))")
PHONE_FIELD = re.compile(
    rf"(?i:(?<![A-Za-z])(?:{PHONE_WORD})\\?[\"']?\s*(?:[=:]|\bis\b|\s)\s*\\?[\"']?)(\+?\(?\d[\d\s().\-]{{5,17}}\d)"
)

EMAIL = re.compile(r"[\w.+%\-]{1,64}@[\w\-]+(?:\.[\w\-]+)+")
PHONE = re.compile(
    r"(?<![\w+.\-])(?:\+\d{1,3}[\s.\-]?(?:\(\d{1,4}\)[\s.\-]?)?\d{2,5}(?:[\s.\-]?\d{2,5}){1,4}"
    r"|\(\d{3}\)\s?\d{3}[\s.\-]\d{4}|\d{3}-\d{3}-\d{4})(?![\w\-]|\.\d)"
)
CARD = re.compile(r"(?<![\w.\-])[3-6]\d{3}(?:[ \-]?\d{2,6}){2,4}(?![\w\-]|\.\d)")
ADDRESS = re.compile(
    r"\b\d{1,5}[A-Za-z]?,? (?:[A-Z][\w'.]*\.? ){1,4}"
    r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Dr|Boulevard|Blvd|Nagar|Marg|Colony|Salai)\b\.?"
)
LONG_TOKEN = re.compile(
    r"(?<![\w/+=.\-])[A-Za-z0-9+/]{40}(?![\w/+=.\-])|(?<![A-Za-z0-9_+\-])[A-Za-z0-9_+\-]{20,}={0,2}(?![A-Za-z0-9_+\-])"
)
DATE_LIKE = re.compile(r"(?:19|20)\d{2}[-_]?[01]\d[-_]?[0-3]\d")


def entropy(text):
    counts = Counter(text)
    return -sum(n / len(text) * math.log2(n / len(text)) for n in counts.values())


def _looks_random(token):
    body = token.rstrip("=")
    digits_needed = 1 if len(body) == 40 else 2  # 40 is the length of an AWS secret key
    return (
        sum(c.isdigit() for c in body) >= digits_needed
        and any(c.isupper() for c in body)
        and any(c.islower() for c in body)
        and not DATE_LIKE.search(body)
        and entropy(body) >= 3.8
    )


def _luhn(digits):
    total = 0
    for i, d in enumerate(reversed(digits)):
        n = int(d) * (2 if i % 2 else 1)
        total += n - 9 if n > 9 else n
    return total % 10 == 0


class Masker:
    """One instance per incident. Call learn() on all texts first so that a secret seen
    in a labelled field is also masked where it appears elsewhere without a label."""

    def __init__(self):
        self._ids = {}  # (kind, value) -> placeholder
        self._spread = {}  # value -> placeholder, for unlabelled repeats

    def _put(self, kind, value):
        key = (kind, value.strip())
        if key not in self._ids:
            number = sum(1 for k, _ in self._ids if k == kind) + 1
            self._ids[key] = f"<{kind}_{number}>"
            distinctive = (
                len(key[1]) >= 8 and any(c.isdigit() for c in key[1])
                if kind == "SECRET"
                else kind == "NAME" and " " in key[1]
            )
            if distinctive:
                self._spread[key[1]] = self._ids[key]
        return self._ids[key]

    def _field(self, kind, pattern, text):
        def swap(m):
            index = next((i for i in range(m.lastindex or 0, 0, -1) if m.group(i) is not None), None)
            value = m.group(index)
            words = value.lower().split()
            if not words or value.strip().lower() in LITERALS or PLACEHOLDER.search(value):
                return m.group(0)
            if kind == "SECRET" and words[0].strip(".,;()") in STATUS_WORDS:
                return m.group(0)
            start, end = m.start(index) - m.start(), m.end(index) - m.start()
            return m.group(0)[:start] + self._put(kind, value) + m.group(0)[end:]

        return pattern.sub(swap, text)

    def mask(self, text):
        def block(m):  # keep the line count so evidence line numbers stay right
            return self._put("SECRET", m.group(0)) + "\n" * m.group(0).count("\n")

        text = PRIVATE_KEY.sub(block, text)
        for value in sorted(self._spread, key=len, reverse=True):
            text = text.replace(value, self._spread[value])
        text = URL_CREDENTIALS.sub(lambda m: m[0] if PLACEHOLDER.fullmatch(m[0]) else self._put("SECRET", m[0]), text)
        text = self._field("SECRET", AUTH_HEADER, text)
        text = KNOWN_TOKEN.sub(lambda m: self._put("SECRET", m[0]), text)
        text = self._field("SECRET", PHRASE_FIELD, text)
        text = self._field("SECRET", SECRET_FIELD, text)
        text = self._field("NAME", NAME_FIELD, text)
        text = self._field("ADDRESS", ADDRESS_FIELD, text)
        # service accounts and git remotes identify systems, not people, and matter as evidence
        text = EMAIL.sub(
            lambda m: (
                m[0] if m[0].endswith(".gserviceaccount.com") or m[0].startswith("git@") else self._put("EMAIL", m[0])
            ),
            text,
        )
        text = CARD.sub(self._card, text)
        text = self._field("PHONE", PHONE_FIELD, text)
        text = PHONE.sub(lambda m: self._put("PHONE", m[0]), text)
        text = ADDRESS.sub(lambda m: self._put("ADDRESS", m[0]), text)
        return LONG_TOKEN.sub(lambda m: self._put("SECRET", m[0]) if _looks_random(m[0]) else m[0], text)

    def _card(self, m):
        digits = re.sub(r"\D", "", m[0])
        return self._put("CARD", m[0]) if 13 <= len(digits) <= 19 and _luhn(digits) else m[0]

    def mask_obj(self, obj, key=""):
        """Mask parsed JSON or CSV data. A sensitive key masks its whole value."""
        if isinstance(obj, dict):
            return {self.mask(str(k)): self.mask_obj(v, str(k)) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self.mask_obj(v, key) for v in obj]
        if obj is None or isinstance(obj, bool):
            return obj
        for kind, words in (
            ("SECRET", rf"(?:.*[_.\-])?(?:{SECRET_WORD})|[a-z0-9]+(?:{SECRET_WORD})"),
            ("NAME", NAME_WORD),
            ("PHONE", PHONE_WORD),
            ("ADDRESS", ADDRESS_WORD),
        ):
            if re.fullmatch(words, key, re.I):
                value = str(obj)
                if value.strip().lower() in LITERALS or PLACEHOLDER.fullmatch(value):
                    return obj
                return self._put(kind, value)
        return self.mask(obj) if isinstance(obj, str) else obj

    def learn(self, texts):
        for text in texts:
            self.mask(text)

    def summary(self):
        return dict(Counter(kind.lower() for kind, _ in self._ids))
