from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, cast


@dataclass
class Settings:
    schema_version: int = 2
    transcription: dict[str, object] = field(default_factory=lambda: {"model": "base", "language": "auto", "device": "auto", "vad": True, "word_timestamps": True})
    subtitle: dict[str, object] = field(default_factory=lambda: {"formats": ["srt"], "overwrite_policy": "skip"})
    translation: dict[str, object] = field(default_factory=lambda: {
        "enabled": False, "target_language": "ko", "output_suffix": "kr",
        "provider": "openai_compatible", "quality": "balanced", "base_url": "",
        "model": "", "api_key_protected": "",
    })
    folder: dict[str, object] = field(default_factory=lambda: {"recursive": True})
    privacy: dict[str, object] = field(default_factory=lambda: {"telemetry": False})
    startup: dict[str, object] = field(default_factory=lambda: {"transcription_assets_ready": False})

    @classmethod
    def load(cls, path: Path) -> Settings:
        if not path.exists():
            return cls()
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        data = cls._migrate(data)
        return cls(
            schema_version=int(cast(Any, data["schema_version"])),
            transcription=cast(dict[str, object], data.get("transcription", cls().transcription)),
            subtitle=cast(dict[str, object], data.get("subtitle", cls().subtitle)),
            translation=cast(dict[str, object], data["translation"]),
            folder=cast(dict[str, object], data.get("folder", cls().folder)),
            privacy=cast(dict[str, object], data.get("privacy", cls().privacy)),
            startup=cast(dict[str, object], data.get("startup", cls().startup)),
        )

    @staticmethod
    def _migrate(data: dict[str, object]) -> dict[str, object]:
        version = int(cast(Any, data.get("schema_version", data.get("schemaVersion", 1))))
        if version > 2:
            raise ValueError("settings file was created by a newer version")
        translation = dict(cast(Any, data.get("translation", {})))
        if "targetLanguage" in translation:
            translation["target_language"] = translation.pop("targetLanguage")
        if "outputSuffix" in translation:
            translation["output_suffix"] = translation.pop("outputSuffix")
        data["translation"] = translation or Settings().translation
        subtitle = dict(cast(Any, data.get("subtitle", {})))
        if version < 2 and subtitle.get("overwrite_policy") in {"ask", "rename"}:
            subtitle["overwrite_policy"] = "skip"
        data["subtitle"] = subtitle or Settings().subtitle
        startup = dict(cast(Any, data.get("startup", {})))
        data["startup"] = startup or Settings().startup
        data["schema_version"] = 2
        data.pop("schemaVersion", None)
        return data

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(path)

    def set_translation_api_key(self, api_key: str) -> None:
        """Store an opt-in provider credential with Windows DPAPI, never as plaintext."""
        from whisper_subtitle.security.secrets import WindowsSecretStore

        self.translation["api_key_protected"] = WindowsSecretStore.protect(api_key) if api_key else ""

    def translation_api_key(self) -> str:
        from whisper_subtitle.security.secrets import WindowsSecretStore

        protected = str(self.translation.get("api_key_protected", ""))
        return WindowsSecretStore.unprotect(protected) if protected else ""
