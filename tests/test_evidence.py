from greengap.evidence.store import EvidenceStore
from greengap.security.mask import Masker


def test_ids_masking_and_duplicates():
    store = EvidenceStore(Masker())
    first = store.add("log", "load", "rejected=650 password=hunter2", "logs/a.log", (3, 3))
    again = store.add("log", "load", "rejected=650 password=hunter2", "logs/a.log", (3, 3))
    second = store.add("ledger", "load", "in=10 out=9")
    assert first is again and first.id == "EV-LOG-0001" and second.id == "EV-LEDGER-0001"
    assert "hunter2" not in first.excerpt_masked
    assert store.get("EV-LOG-9999") is None and store.kinds() == ["LEDGER", "LOG"]
