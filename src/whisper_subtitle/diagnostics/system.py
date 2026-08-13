from __future__ import annotations

import json
import platform
import shutil
import sys
from pathlib import Path


def collect() -> dict[str, object]:
    return {"python": sys.version, "platform": platform.platform(), "machine": platform.machine(),
            "ffprobe": shutil.which("ffprobe"), "ffmpeg": shutil.which("ffmpeg"),
            "llama_server": shutil.which("llama-server")}


def export_json(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(collect(), ensure_ascii=False, indent=2), encoding="utf-8")

