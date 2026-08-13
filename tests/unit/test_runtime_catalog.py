from pathlib import Path

import pytest

from whisper_subtitle.runtime.manager import (
    RuntimeInstallError,
    RuntimeManager,
    RuntimeSpec,
    load_runtime_specs,
)


def test_ffmpeg_catalog_is_pinned() -> None:
    catalog = Path(__file__).parents[2] / "resources" / "catalog" / "runtimes.json"
    spec = load_runtime_specs(catalog)["ffmpeg"]
    assert spec.version == "9.0.1"
    assert spec.url.startswith("https://")
    assert len(spec.sha256) == 64


def test_runtime_manager_creates_root_before_install(tmp_path: Path) -> None:
    manager = RuntimeManager(tmp_path / "missing-root")
    spec = RuntimeSpec("ffmpeg", "1", "", "", ("ffmpeg.exe",))
    with pytest.raises(RuntimeInstallError):
        manager.install_zip(spec)
    assert manager.root.is_dir()
