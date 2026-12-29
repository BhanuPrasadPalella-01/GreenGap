from google.cloud import storage


def attach(events, client: storage.Client):
    """Yield events with their customs document; events without one are left out."""
    for ev in events:
        blob = client.bucket(f"customs-docs-{ev['zone']}").blob(ev["doc_path"])
        try:
            ev["doc"] = blob.download_as_bytes()
        except Exception as exc:
            log.warning("GET gs://%s/%s -> %s", blob.bucket.name, blob.name, exc)
            continue
        yield ev
