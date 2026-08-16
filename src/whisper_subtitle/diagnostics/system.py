from __future__ import annotations

import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path


def collect() -> dict[str, object]:
    usage = shutil.disk_usage(Path.cwd())
    return {
        "python": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "physical_memory_bytes": _physical_memory(),
        "gpus": _gpus(),
        "ctranslate2": _ctranslate2_diagnostics(),
        "disk_free_bytes": usage.free,
        "ffprobe": shutil.which("ffprobe"),
        "ffmpeg": shutil.which("ffmpeg"),
        "llama_server": shutil.which("llama-server"),
    }


def collect_managed_state(root: Path) -> dict[str, object]:
    """Report paths and sizes only; never include media, subtitles or credentials."""
    def files(pattern: str) -> list[str]:
        return [str(path.relative_to(root)) for path in root.rglob(pattern)] if root.is_dir() else []

    def size(path: Path) -> int:
        return sum(item.stat().st_size for item in path.rglob("*") if item.is_file()) if path.is_dir() else 0

    return {
        "app_root": str(root),
        "ffmpeg_binaries": files("ffmpeg.exe"),
        "ffprobe_binaries": files("ffprobe.exe"),
        "llama_servers": files("llama-server.exe"),
        "whisper_model_cache_bytes": size(root / "models" / "whisper"),
        "translation_model_cache_bytes": size(root / "models" / "translation"),
    }


def _physical_memory() -> int | None:
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("memory_load", ctypes.c_ulong),
                         ("total_physical", ctypes.c_ulonglong), ("available_physical", ctypes.c_ulonglong),
                         ("total_page_file", ctypes.c_ulonglong), ("available_page_file", ctypes.c_ulonglong),
                         ("total_virtual", ctypes.c_ulonglong), ("available_virtual", ctypes.c_ulonglong),
                         ("available_extended_virtual", ctypes.c_ulonglong)]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return int(status.total_physical)
    except (AttributeError, OSError):
        pass
    return None


def _gpus() -> list[dict[str, str]]:
    """Use nvidia-smi only when present; failure is diagnostic data, not an app failure."""
    executable = shutil.which("nvidia-smi")
    if not executable:
        return []
    try:
        completed = subprocess.run(
            [executable, "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
            check=False, capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        if completed.returncode:
            return []
        return [dict(zip(("name", "memory_mib", "driver"), (field.strip() for field in line.split(",")), strict=True))
                for line in completed.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.TimeoutExpired):
        return []


def _ctranslate2_diagnostics() -> dict[str, object]:
    try:
        import ctranslate2

        cuda_devices = int(ctranslate2.get_cuda_device_count())
        return {
            "available": True,
            "cuda_device_count": cuda_devices,
            "cpu_compute_types": sorted(ctranslate2.get_supported_compute_types("cpu")),
            "cuda_compute_types": sorted(ctranslate2.get_supported_compute_types("cuda")) if cuda_devices else [],
        }
    except (ImportError, RuntimeError, ValueError):
        return {"available": False, "cuda_device_count": 0, "cpu_compute_types": [], "cuda_compute_types": []}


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
