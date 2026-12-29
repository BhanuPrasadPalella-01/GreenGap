"""Bundle formats. An adapter is a module with three things:

  NAME                   shown in the package
  matches(paths) -> bool does this folder use the format? `paths` are relative POSIX paths
  section(path) -> str   which part of the bundle a file belongs to, from SECTIONS

The first match wins. To support a new format, add a module and put it at the front.
"""

from . import generic, level1, native

SECTIONS = (
    "manifest",
    "signal",
    "alerts",
    "logs",
    "metrics",
    "runs",
    "changes",
    "lineage",
    "past_incidents",
    "code",
    "tickets",
    "other",
)
ADAPTERS = [native, level1, generic]


def choose(paths):
    return next(a for a in ADAPTERS if a.matches(paths))
