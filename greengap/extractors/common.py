"""Small helpers shared by the extractors: time, numbers, robust statistics, names."""

import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from statistics import median

MAX_COUNT = 10**18
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
ISO = re.compile(
    r"(\d{4})[-/](\d\d)[-/](\d\d)(?:[T _](\d\d):(\d\d)(?::(\d\d)(?:[.,](\d{1,9}))?)?\s?(Z|UTC|[+-]\d\d:?\d\d)?)?"
)
APACHE = re.compile(
    r"\b(\d{1,2})[/ -]([A-Z][a-z]{2})[a-z]*[/ -](\d{4})[: ,T]{1,2}(\d\d):(\d\d):(\d\d)(?: ([+-]\d{4}))?"
)
SYSLOG = re.compile(r"\b([A-Z][a-z]{2}) {1,2}(\d{1,2}) (\d\d):(\d\d):(\d\d)\b")
NUMERIC = re.compile(r"^\W{0,2}(\d\d)[/.](\d\d)[/.](\d{4}),? (\d\d):(\d\d)(?::(\d\d))?")
KLOG = re.compile(r"^[IWEF](\d\d)(\d\d) (\d\d):(\d\d):(\d\d)")
CLOCK = re.compile(r"^\W{0,2}(\d\d):(\d\d)(?::(\d\d))?(?=\W|$)")
EPOCH = re.compile(r"^\W{0,2}(1[5-9]\d{8})(\d{3})?(?:\.\d+)?(?=\W|$)")


def parse_ts(value, reference=None):
    """First timestamp in `value` as an aware UTC datetime, or None. Times without a zone are read
    as UTC. `reference` supplies the missing date for clock-only and year-less timestamps."""
    if value is None or isinstance(value, bool):
        return None
    text = str(value)
    try:
        if reference and (m := KLOG.search(text)):
            return _without_year(reference, *(int(m[i]) for i in range(1, 6)))
        if m := NUMERIC.search(text):
            return _day_or_month_first(m, reference)
        if reference and (m := SYSLOG.match(text)):
            return _without_year(reference, MONTHS[m[1].lower()], *(int(m[i]) for i in range(2, 6)))
        if m := ISO.search(text):
            zone = (m[8] or "").replace("UTC", "Z")
            fraction = (m[7] or "").ljust(6, "0")[:6]
            return _aware(*(int(m[i] or 0) for i in range(1, 7)), int(fraction), zone)
        if m := APACHE.search(text):
            return _aware(int(m[3]), MONTHS[m[2].lower()], int(m[1]), int(m[4]), int(m[5]), int(m[6]), 0, m[7] or "")
        if m := EPOCH.search(text):
            return datetime.fromtimestamp(int(m[1]), timezone.utc)
        if reference and (m := SYSLOG.search(text)):
            return _without_year(reference, MONTHS[m[1].lower()], *(int(m[i]) for i in range(2, 6)))
        if reference and (m := CLOCK.search(text)):
            found = reference.replace(hour=int(m[1]), minute=int(m[2]), second=int(m[3] or 0), microsecond=0)
            return found - timedelta(days=1) if found > reference + timedelta(hours=1) else found
    except (ValueError, KeyError, OverflowError):
        pass
    return None


def _without_year(reference, *parts):
    """The reading nearest to the incident, so that a line from December fits an incident in January."""
    found = []
    for year in (reference.year - 1, reference.year, reference.year + 1):
        try:
            found.append(_aware(year, *parts, 0, ""))
        except ValueError:  # 29 February in another year
            continue
    return min(found, key=lambda ts: abs(ts - reference), default=None)


def _day_or_month_first(m, reference):
    """03/04/2026 has two readings. Take the only possible one, else the one nearer to the incident."""
    a, b, year, *clock = (int(x or 0) for x in m.groups())
    readings = [_aware(year, month, day, *clock, 0, "") for day, month in ((a, b), (b, a)) if month <= 12 and day <= 31]
    return min(readings, key=lambda ts: abs(ts - reference) if reference else timedelta(0), default=None)


def _aware(year, month, day, hour, minute, second, micro, zone):
    offset = timedelta(0)
    if zone not in ("", "Z"):
        sign = -1 if zone[0] == "-" else 1
        offset = sign * timedelta(hours=int(zone[1:3]), minutes=int(zone[-2:]))
    return datetime(year, month, day, hour, minute, second, micro, timezone(offset)).astimezone(timezone.utc)


def show(ts):
    return ts.strftime("%Y-%m-%d %H:%M:%SZ") if ts else "unknown time"


def plain(value):
    """A number as a person writes it: no exponent, at most four decimals."""
    return f"{value:.4f}".rstrip("0").rstrip(".")


def number(value):
    """A non-negative whole count, or None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, float):
        return int(value) if value.is_integer() and 0 <= value < MAX_COUNT else None
    if isinstance(value, int):
        return value if 0 <= value < MAX_COUNT else None
    text = str(value).strip().replace(",", "").replace("_", "")
    return int(text) if re.fullmatch(r"\d{1,18}", text) else None


def real(value):
    try:
        found = float(str(value).replace(",", ""))
    except ValueError:
        return None
    return found if abs(found) < 1e300 else None  # also drops nan and inf


def band(values, k, floor):
    """(median, allowed distance) using the median absolute deviation."""
    centre = median(values)
    spread = median(abs(v - centre) for v in values)
    return centre, max(k * 1.4826 * spread, floor)


@lru_cache(maxsize=100_000)
def words(text):
    """Lower-case words. Splits snake_case, kebab-case and camelCase."""
    return re.findall(r"[a-z0-9]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(text)).lower())


def mentions(text, name):
    """True if the words of `name` appear in a row in `text`."""
    haystack, needle = f" {' '.join(words(text))} ", " ".join(words(name))
    return bool(needle) and f" {needle} " in haystack


def count_kind(key, table):
    """Which count a key such as 'rowsWritten' stands for, or None."""
    wanted = "".join(words(key))
    return next((kind for kind, names in table.items() for n in names if "".join(words(n)) == wanted), None)


def hunks(lines):
    """The hunks of a unified diff as lists of lines. It counts lines, because a removed SQL comment looks like a
    file header.
    """
    found, left, right = [], 0, 0
    for line in lines:
        if left > 0 or right > 0:
            found[-1].append(line)
            left -= line[:1] not in ("+", "\\")
            right -= line[:1] not in ("-", "\\")
        elif m := re.match(r"@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@", line):
            found.append([])
            left, right = int(m[1] or 1), int(m[2] or 1)
    return found
