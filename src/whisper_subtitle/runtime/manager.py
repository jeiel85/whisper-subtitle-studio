from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from whisper_subtitle.runtime.download import download_verified


class RuntimeInstallError(RuntimeError):
    pass


@dataclass(frozen=True)
class RuntimeSpec:
    name: str
    version: str
    url: str
    sha256: str
    required_files: tuple[str, ...]


class RuntimeManager:
    def __init__(self, root: Path) -> None:
        self.root = root

    def install_zip(self, spec: RuntimeSpec, progress_callback: Callable[[float], None] | None = None) -> Path:
        self.root.mkdir(parents=True, exist_ok=True)
        if not spec.url or not spec.sha256 or not spec.version:
            raise RuntimeInstallError(f"{spec.name} catalog is not pinned")
        install_dir = self.root / spec.name / spec.version
        if self._valid(install_dir, spec.required_files):
            return install_dir
        temporary = Path(tempfile.mkdtemp(prefix=f"{spec.name}-", dir=self.root))
        try:
            archive = temporary / "runtime.zip"
            download_verified(spec.url, archive, spec.sha256, progress_callback=progress_callback)
            with zipfile.ZipFile(archive) as zipped:
                if any(member.filename.startswith(("/", "\\")) or ".." in Path(member.filename).parts for member in zipped.infolist()):
                    raise RuntimeInstallError("archive contains unsafe paths")
                zipped.extractall(temporary / "extract")
            extracted = temporary / "extract"
            candidates = [extracted, *[path for path in extracted.iterdir() if path.is_dir()]]
            source = next((candidate for candidate in candidates if self._valid(candidate, spec.required_files)), None)
            if source is None:
                raise RuntimeInstallError("runtime archive does not contain required files")
            install_dir.parent.mkdir(parents=True, exist_ok=True)
            if install_dir.exists():
                shutil.rmtree(install_dir)
            shutil.move(str(source), str(install_dir))
            return install_dir
        finally:
            shutil.rmtree(temporary, ignore_errors=True)

    def find_required_file(self, install_dir: Path, filename: str) -> Path:
        path = next(install_dir.rglob(filename), None)
        if path is None:
            raise RuntimeInstallError(f"runtime installation is missing {filename}")
        return path

    @staticmethod
    def _valid(root: Path, required_files: tuple[str, ...]) -> bool:
        return root.is_dir() and all(next(root.rglob(file), None) is not None for file in required_files)


def load_runtime_specs(path: Path) -> dict[str, RuntimeSpec]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {name: RuntimeSpec(name, str(item.get("version", "")), str(item.get("url", "")), str(item.get("sha256", "")), tuple(item.get("required_files", []))) for name, item in payload.items()}
