from __future__ import annotations

from pathlib import Path

VIDEO_EXTENSIONS = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".m4v", ".webm", ".ts", ".mts", ".m2ts"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}


class MediaScanner:
    def scan(self, path: Path, recursive: bool = True, include_audio: bool = True) -> list[Path]:
        extensions = VIDEO_EXTENSIONS | (AUDIO_EXTENSIONS if include_audio else set())
        if path.is_file():
            return [path] if path.suffix.lower() in extensions else []
        iterator = path.rglob("*") if recursive else path.glob("*")
        return sorted(p for p in iterator if p.is_file() and p.suffix.lower() in extensions and not p.name.startswith("."))

