from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from whisper_subtitle.domain.models import SubtitleSegment, WordTiming
from whisper_subtitle.subtitle.io import segment_to_dict


def project_path(source_media: Path, output_dir: Path) -> Path:
    """Return the versioned Release 1.0 project-file location for a media source."""
    return output_dir / f"{source_media.stem}.wssproject"


@dataclass(frozen=True)
class SubtitleProject:
    source_media: Path
    source_language: str
    segments: list[SubtitleSegment]
    schema_version: int = 1

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"schema_version": self.schema_version, "source_media": str(self.source_media),
                   "source_language": self.source_language, "segments": [segment_to_dict(s) for s in self.segments]}
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(path)

    @classmethod
    def load(cls, path: Path) -> SubtitleProject:
        payload = json.loads(path.read_text(encoding="utf-8"))
        segments = []
        for item in payload["segments"]:
            words = tuple(WordTiming(**word) for word in item.get("words", []))
            segments.append(SubtitleSegment(**{key: value for key, value in item.items() if key not in {"words", "flags"}}, words=words, flags=frozenset(item.get("flags", []))))
        return cls(Path(payload["source_media"]), payload["source_language"], segments, int(payload.get("schema_version", 1)))
