from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class AppPaths:
    root: Path

    @classmethod
    def discover(cls) -> AppPaths:
        executable_dir = Path(sys.executable).parent
        portable = executable_dir / "portable.flag"
        if portable.exists():
            return cls(executable_dir / "data")
        local_app_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return cls(local_app_data / "WhisperSubtitleStudio")

    def ensure(self) -> None:
        for directory in ("config", "data", "cache", "models", "runtime", "logs", "jobs"):
            (self.root / directory).mkdir(parents=True, exist_ok=True)

    @property
    def settings_file(self) -> Path:
        return self.root / "config" / "settings.json"

    @property
    def database_file(self) -> Path:
        return self.root / "data" / "studio.sqlite3"
