from __future__ import annotations

from pathlib import Path

VIDEO_EXTENSIONS = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".m4v", ".webm", ".ts", ".mts", ".m2ts"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus"}


class MediaScanner:
    def scan(
        self, path: Path, recursive: bool = True, include_audio: bool = True,
        include_hidden: bool = False, follow_symlinks: bool = False,
    ) -> list[Path]:
        extensions = VIDEO_EXTENSIONS | (AUDIO_EXTENSIONS if include_audio else set())
        if path.is_file():
            return [path] if self._eligible(path, extensions, include_hidden, follow_symlinks) else []
        iterator = path.rglob("*") if recursive else path.glob("*")
        return sorted(p for p in iterator if self._eligible(p, extensions, include_hidden, follow_symlinks))

    @staticmethod
    def _eligible(path: Path, extensions: set[str], include_hidden: bool, follow_symlinks: bool) -> bool:
        if not path.is_file() or path.suffix.lower() not in extensions:
            return False
        if path.is_symlink() and not follow_symlinks:
            return False
        if not include_hidden and any(part.startswith(".") for part in path.parts):
            return False
        return True
