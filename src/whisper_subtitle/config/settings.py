from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Settings:
    schema_version: int = 1
    transcription: dict[str, object] = field(default_factory=lambda: {"model": "small", "language": "auto", "device": "auto", "vad": True, "word_timestamps": True})
    subtitle: dict[str, object] = field(default_factory=lambda: {"formats": ["srt"], "overwrite_policy": "ask"})
    translation: dict[str, object] = field(default_factory=lambda: {"enabled": False, "target_language": "ko", "output_suffix": "kr", "provider": "local", "quality": "balanced"})
    folder: dict[str, object] = field(default_factory=lambda: {"recursive": True})
    privacy: dict[str, object] = field(default_factory=lambda: {"telemetry": False})

    @classmethod
    def load(cls, path: Path) -> Settings:
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8"))
        data.setdefault("schema_version", 1)
        return cls(**{key: data[key] for key in ("schema_version", "transcription", "subtitle", "translation", "folder", "privacy") if key in data})

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)

