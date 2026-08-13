from __future__ import annotations

import hashlib
from pathlib import Path


def fingerprint(path: Path, sample_bytes: int = 1024 * 1024) -> str:
    """Stable lightweight identity from metadata plus first/last content samples."""
    stat = path.stat()
    digest = hashlib.sha256()
    digest.update(str(path.resolve()).encode("utf-8", "surrogateescape"))
    digest.update(f"{stat.st_size}:{stat.st_mtime_ns}".encode())
    with path.open("rb") as stream:
        digest.update(stream.read(sample_bytes))
        if stat.st_size > sample_bytes:
            stream.seek(max(0, stat.st_size - sample_bytes))
            digest.update(stream.read(sample_bytes))
    return digest.hexdigest()
