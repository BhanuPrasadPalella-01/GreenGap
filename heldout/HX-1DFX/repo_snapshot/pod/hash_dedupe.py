import hashlib


def key(doc):
    """Same parcel and same image bytes means the same proof of delivery."""
    return doc["parcel_no"], hashlib.sha256(doc["image"]).hexdigest()


def dedupe(docs):
    seen = set()
    for doc in docs:
        k = key(doc)
        if k not in seen:
            seen.add(k)
            yield doc
