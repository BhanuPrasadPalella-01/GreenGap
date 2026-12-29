"""Evidence items. Every claim in a package must cite one of these IDs."""

from pydantic import BaseModel


class Evidence(BaseModel):
    id: str
    kind: str
    source: str
    path: str | None = None
    lines: tuple[int, int] | None = None
    excerpt_masked: str


class EvidenceStore:
    def __init__(self, masker):
        self._masker = masker
        self._items = {}
        self._seen = {}

    def add(self, kind, source, excerpt, path=None, lines=None):
        """Store a masked excerpt. Adding the same evidence twice returns the first item."""
        kind = kind.upper()
        if not kind.isalpha():
            raise ValueError(f"evidence kind must be letters only: {kind!r}")
        excerpt = self._masker.mask(excerpt)
        key = (kind, source, path, lines, excerpt)
        if key not in self._seen:
            number = sum(1 for item in self._items.values() if item.kind == kind) + 1
            item = Evidence(
                id=f"EV-{kind}-{number:04d}", kind=kind, source=source, path=path, lines=lines, excerpt_masked=excerpt
            )
            self._items[item.id] = self._seen[key] = item
        return self._seen[key]

    def get(self, evidence_id):
        return self._items.get(evidence_id)

    def list(self, kind=None):
        return [i for i in self._items.values() if kind is None or i.kind == kind.upper()]

    def kinds(self):
        return sorted({i.kind for i in self._items.values()})
