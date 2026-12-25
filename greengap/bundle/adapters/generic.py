"""Best guess for an unknown folder layout, from file and folder names."""
import re

NAME = "generic"
HINTS = [
    ("manifest", r"manifest|incident_?(?:info|meta|details)|metadata\.json$"),
    ("past_incidents", r"past|histor(?:y|ical)_?incident|previous_incident|postmortem|known_issue"),
    ("signal", r"signal|trigger"),
    ("alerts", r"alert|alarm|page[rd]"),
    ("lineage", r"lineage|dependenc|topology|dag"),
    ("changes", r"change|commit|deploy|release|git_log"),
    ("tickets", r"ticket|jira|issue|slack"),
    ("runs", r"run|execution|job_history|task_instance"),
    ("metrics", r"metric|timeseries|row_?count"),
    ("logs", r"log|stdout|stderr|trace"),
    ("code", r"repo|src|code|config|sql"),
]
CODE = re.compile(r"\.(?:py|sql|java|scala|go|js|ts|sh|tf|ya?ml|toml|ini|cfg|conf|properties|patch|diff)$", re.I)


def matches(paths):
    return True


def section(path):
    if path.lower().endswith(".log"):
        return "logs"
    parts = path.lower().split("/")
    for part in [parts[-1], *reversed(parts[:-1])]:     # the file name is a better hint than its folder
        for name, pattern in HINTS:
            if re.search(rf"(?:^|[^a-z])(?:{pattern})", part):
                if CODE.search(path) and name not in ("lineage", "changes"):
                    return "code"
                return name
    return "code" if CODE.search(path) else "other"
