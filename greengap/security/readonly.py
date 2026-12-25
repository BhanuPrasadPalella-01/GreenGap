"""Hashes a bundle folder so a run can prove that it changed nothing."""
import hashlib
import os
from pathlib import Path

# Scoring keys. Their size and modification time are hashed, but they are never opened.
ANSWER_FILES = {"answer.json"}


def hash_bundle(folder):
    """SHA-256 over every path, file mode and file content, in sorted order."""
    root = Path(folder)
    digest = hashlib.sha256()

    def add(*parts):
        for part in parts:
            data = part if isinstance(part, bytes) else str(part).encode("utf-8", "surrogateescape")
            digest.update(len(data).to_bytes(8, "big") + data)

    for path in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()):
        info = path.lstat()
        add(path.relative_to(root).as_posix(), oct(info.st_mode))
        if path.is_symlink():
            add("link", os.readlink(path))
        elif path.name.lower() in ANSWER_FILES:
            add("unread", info.st_size, info.st_mtime_ns)
        elif path.is_file():
            content = hashlib.sha256()
            with path.open("rb") as handle:
                while chunk := handle.read(1 << 20):
                    content.update(chunk)
            add("file", content.digest())
    return digest.hexdigest()
