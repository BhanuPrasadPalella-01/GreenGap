"""Groups error lines from the logs by their shape, so 5,000 lines become a few signatures."""

import re

from .common import parse_ts, show

LEVEL = re.compile(
    (
        r"\b(ERROR|FATAL|CRITICAL|SEVERE|WARN(?:ING)?|INFO|DEBUG|NOTICE|TRACE)\b|\b(err|crit|emerg):|(?i:\"?(?:level"
        r"|severity)\"?\s*[=:]\s*\"?(\w+))"
    )
)
TROUBLE = re.compile(
    r"\b[A-Za-z_.]*(?:Error|Exception)\b"
    r"|(?i:(?<![0-9a-z_] )\b(?:error|failed|failure|denied|refused|timed out|timeout|unavailable|exceeded"
    r"|unauthorized|forbidden)\b(?!\s*[=:]\s*(?:0|false|none)\b))"
)
# what a scheduler, a shell or a client says when it stops, often without a level
STOPPED = re.compile(
    r"(?i)\bOOMKilled\b|\bgiving up\b|\bconnection (?:timed out|refused|reset)\b"
    r"|\bexit(?:ed with)?[ _]?(?:code|status)\s?[=: ]\s?[1-9]\d{0,2}\b"
)
# 01-21 14:08:48.000 E name message, or E0121 14:08:48.000 name] message
LETTER = re.compile(r"^\[?[\d\-/:.,TZ+ ]{8,40}\]?\s+([EFWIDN])\s|^([EFWI])\d{4} \d\d:\d\d")
NEGATED = re.compile(r"(?i)\b(?:no|0|zero|without)\s+(?:\w+\s+)?(?:errors?|failed|failures?|exceptions?|timeouts?)\b")
HTTP = re.compile(r"(?i)\b(?:status(?:[_ ]?code)?|http(?:/\d(?:\.\d)?)?|code|response)\W{0,3}[45]\d\d\b")
NOISE = re.compile(r"^\s*(?:Traceback \(most recent|File \"|at [\w.$]+\()")
SHAPE = [
    (re.compile(p), r)
    for p, r in (
        (r"\d{4}[-/]\d\d[-/]\d\d(?:[T _]\d\d:\d\d(?::\d\d(?:[.,]\d+)?)?)?(?:Z|[+-]\d\d:?\d\d)?", "<time>"),
        (r"\b\d\d:\d\d(?::\d\d(?:[.,]\d+)?)?\b", "<time>"),
        (r"<[A-Z]+_\d+>", "<masked>"),
        (r"\b[0-9a-f]{8}-[0-9a-f\-]{27}\b", "<id>"),
        (r"\b(?=[a-f]*\d)[0-9a-f]{7,}\b", "<id>"),
        (r"(?<![\w.])(?![45]\d\d\b)\d[\d,.]*(?![\w.])", "<n>"),
        (r"\s+", " "),
    )
]


def cluster_errors(bundle, graph, window):
    clusters = {}
    for file in bundle.files:
        if file.section != "logs":
            continue
        for number, line in enumerate(file.lines, 1):
            level = _level(line)
            if not level:
                continue
            shape = line
            for pattern, replacement in SHAPE:
                shape = pattern.sub(replacement, shape)
            shape = shape.strip()[:300]
            named = graph.named_in(re.sub(r"\S+\.(?:py|java|sql|scala)\b", " ", line))
            component = (named[0] if named else None) or graph.find(file.path.rsplit("/", 1)[-1].rsplit(".", 1)[0])
            ts = parse_ts(line, window[1])
            found = clusters.setdefault(
                (shape, component),
                {
                    "signature": shape,
                    "level": level,
                    "component": component,
                    "count": 0,
                    "count_before_window": 0,
                    "first": None,
                    "last": None,
                    "path": file.path,
                    "line": None,
                    "sample": None,
                },
            )
            if ts and window[0] and ts < window[0]:
                found["count_before_window"] += 1
                continue
            found["count"] += 1
            if found["line"] is None:
                found.update(line=number, path=file.path, sample=line.strip()[:500])
            if ts:
                found["first"] = min(filter(None, (found["first"], ts)))
                found["last"] = max(filter(None, (found["last"], ts)))
    result = [c for c in clusters.values() if c["count"]]
    for c in result:
        c["new"] = c["count_before_window"] == 0
    return sorted(
        result, key=lambda c: (c["level"] != "ERROR", not c["new"], c["first"] is None, c["first"] or 0, -c["count"])
    )


def _level(line):
    if NOISE.match(line) or not line.strip():
        return None
    m = LEVEL.search(line)
    level = (m[1] or m[2] or m[3]).upper() if m else ""
    if not m and (letter := LETTER.match(line)):
        level = {"E": "ERROR", "F": "FATAL", "W": "WARN"}.get(letter[1] or letter[2], "INFO")
    if level in ("ERROR", "FATAL", "CRITICAL", "SEVERE", "ERR", "CRIT", "EMERG"):
        return "ERROR"
    if level.startswith("WARN"):
        # a refused call is more than a one-letter warning
        return "ERROR" if not m and (HTTP.search(line) or TROUBLE.search(line)) else "WARN"
    if HTTP.search(line):
        return "ERROR"
    if level in ("INFO", "DEBUG", "NOTICE", "TRACE") or NEGATED.search(line):
        return None
    return "ERROR" if TROUBLE.search(line) or STOPPED.search(line) else None


def describe(c):
    seen = f"first {show(c['first'])}, last {show(c['last'])}" if c["first"] else "no timestamps"
    return (
        f"{c['level']} seen {c['count']} time(s) in the window ({seen}), {c['count_before_window']} before it. "
        f"Example: {c['sample']}"
    )
