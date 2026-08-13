from __future__ import annotations

import json
import platform
import shutil
import sys
import zipfile
from pathlib import Path


def collect() -> dict[str, object]:
    return {"python": sys.version, "platform": platform.platform(), "machine": platform.machine(),
            "ffprobe": shutil.which("ffprobe"), "ffmpeg": shutil.which("ffmpeg"),
            "llama_server": shutil.which("llama-server")}


def export_json(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(collect(), ensure_ascii=False, indent=2), encoding="utf-8")


def export_bundle(path: Path, runtime: dict[str, object], log_file: Path | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("system.json", json.dumps(collect(), ensure_ascii=False, indent=2))
        archive.writestr("runtime.json", json.dumps(runtime, ensure_ascii=False, indent=2))
        if log_file and log_file.is_file():
            archive.write(log_file, "app.log")
