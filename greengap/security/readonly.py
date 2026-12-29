"""Hashes a bundle folder so a run can prove that it changed nothing."""

import hashlib
import os
import re
from pathlib import Path

# Scoring keys. Their size and modification time are hashed, but they are never opened.
ANSWER_FILE = re.compile(
    r"(?i)(?:answers?|solutions?|answer[ _\-]?keys?|expected[ _\-](?:answers?|diagnosis)|ground[ _\-]?truth)"
    r"(?:\.(?:jsonl?|ya?ml|md|txt|csv))?"
)


def is_answer_file(path):
    """`path` is relative to the incident. A folder with such a name hides everything in it."""
    return any(map(ANSWER_FILE.fullmatch, Path(path).parts))


def hash_bundle(folder, portable=False):
    """SHA-256 over every path, file mode and file content, in sorted order.

    The portable form leaves out modes and scoring keys, so that a copy of the bundle on another machine gets
    the same hash.
    """
    root = Path(folder)
    digest = hashlib.sha256()

    def add(*parts):
        for part in parts:
            data = part if isinstance(part, bytes) else str(part).encode("utf-8", "surrogateescape")
            digest.update(len(data).to_bytes(8, "big") + data)

    for path in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()):
        info = path.lstat()
        if portable and is_answer_file(path.relative_to(root)):
            continue
        add(path.relative_to(root).as_posix(), "" if portable else oct(info.st_mode))
        if path.is_symlink():
            add("link", os.readlink(path))
        elif path.is_file() and is_answer_file(path.relative_to(root)):
            add("unread", info.st_size, info.st_mtime_ns)
        elif path.is_file():
            content = hashlib.sha256()
            with path.open("rb") as handle:
                while chunk := handle.read(1 << 20):
                    content.update(chunk)
            add("file", content.digest())
    return digest.hexdigest()
