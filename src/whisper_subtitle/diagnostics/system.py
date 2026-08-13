from __future__ import annotations

import json
import os
import platform
import shutil
import sqlite3
import sys
import zipfile
from pathlib import Path


def collect() -> dict[str, object]:
    usage = shutil.disk_usage(Path.cwd())
    return {"python": sys.version, "platform": platform.platform(), "machine": platform.machine(),
            "cpu_count": os.cpu_count(), "disk_free_bytes": usage.free,
            "ffprobe": shutil.which("ffprobe"), "ffmpeg": shutil.which("ffmpeg"),
            "llama_server": shutil.which("llama-server")}


def verify_database(path: Path) -> bool:
    try:
        connection = sqlite3.connect(path)
        connection.execute("CREATE TABLE IF NOT EXISTS diagnostic_probe (id INTEGER PRIMARY KEY)")
        connection.execute("INSERT INTO diagnostic_probe DEFAULT VALUES")
        connection.commit()
        connection.close()
        return True
    except sqlite3.Error:
        return False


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
