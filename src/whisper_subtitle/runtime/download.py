from __future__ import annotations

import hashlib
import shutil
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from urllib.request import Request, urlopen


class DownloadError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_verified(
    url: str, destination: Path, expected_sha256: str, min_size: int = 1, attempts: int = 3,
    progress_callback: Callable[[float], None] | None = None,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Keep the staging file on the destination volume so the final replace is atomic on Windows.
    temporary_dir = Path(tempfile.mkdtemp(prefix=".whisper-subtitle-download-", dir=destination.parent))
    temporary = temporary_dir / (destination.name + ".download")
    try:
        for attempt in range(attempts):
            try:
                request = Request(url, headers={"User-Agent": "WhisperSubtitleStudio/0.1"})
                with urlopen(request, timeout=60) as response, temporary.open("wb") as output:
                    headers = getattr(response, "headers", None)
                    total = int(headers.get("Content-Length", 0)) if headers else 0
                    received = 0
                    while chunk := response.read(1024 * 1024):
                        output.write(chunk)
                        received += len(chunk)
                        if progress_callback and total:
                            progress_callback(min(1.0, received / total))
                break
            except Exception:
                temporary.unlink(missing_ok=True)
                if attempt == attempts - 1:
                    raise
                time.sleep(2**attempt)
        if temporary.stat().st_size < min_size:
            raise DownloadError("downloaded file is unexpectedly small")
        if sha256(temporary).lower() != expected_sha256.lower():
            raise DownloadError("SHA-256 checksum mismatch")
        temporary.replace(destination)
    except Exception as exc:
        if isinstance(exc, DownloadError):
            raise
        raise DownloadError(f"download failed: {exc}") from exc
    finally:
        shutil.rmtree(temporary_dir, ignore_errors=True)
