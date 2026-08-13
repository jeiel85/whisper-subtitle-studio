from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import tempfile
from urllib.request import Request, urlopen


class DownloadError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_verified(url: str, destination: Path, expected_sha256: str, min_size: int = 1) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_dir = Path(tempfile.mkdtemp(prefix="whisper-subtitle-download-"))
    temporary = temporary_dir / (destination.name + ".download")
    try:
        request = Request(url, headers={"User-Agent": "WhisperSubtitleStudio/0.1"})
        with urlopen(request, timeout=60) as response, temporary.open("wb") as output:
            shutil.copyfileobj(response, output)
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

