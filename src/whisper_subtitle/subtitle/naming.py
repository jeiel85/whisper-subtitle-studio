from __future__ import annotations

from pathlib import Path

LANGUAGE_OUTPUT_SUFFIX = {"ko": "kr", "en": "en", "ja": "ja", "zh": "zh"}


def subtitle_path(media: Path, language: str, extension: str, output_dir: Path | None = None) -> Path:
    suffix = LANGUAGE_OUTPUT_SUFFIX.get(language, language)
    return (output_dir or media.parent) / f"{media.stem}.{suffix}.{extension.lstrip('.') }"


def resolve_collision(path: Path, policy: str) -> Path | None:
    if not path.exists():
        return path
    if policy == "skip":
        return None
    if policy == "overwrite":
        return path
    if policy == "rename":
        index = 1
        while True:
            candidate = path.with_name(f"{path.stem}.{index}{path.suffix}")
            if not candidate.exists():
                return candidate
            index += 1
    raise FileExistsError(path)

