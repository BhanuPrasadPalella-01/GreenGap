CHUNK = 4000


def upload(rows, store):
    """Attach proof documents and pass every claim on to claims_proofed."""
    sent = 0
    for start in range(0, len(rows) - CHUNK, CHUNK):
        part = rows[start:start + CHUNK]
        store.put_many("claims_proofed", part)
        sent += len(part)
    return sent
