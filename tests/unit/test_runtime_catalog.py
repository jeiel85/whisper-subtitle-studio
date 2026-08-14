from pathlib import Path

import pytest

from whisper_subtitle.runtime import download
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


def test_llama_catalog_is_pinned() -> None:
    catalog = Path(__file__).parents[2] / "resources" / "catalog" / "runtimes.json"
    spec = load_runtime_specs(catalog)["llama_server"]
    assert spec.version == "b10410"
    assert len(spec.sha256) == 64


def test_local_runtime_finds_loopback_port() -> None:
    from whisper_subtitle.runtime.process import LocalLlamaServer

    assert 1 <= LocalLlamaServer.available_port() <= 65535


def test_local_runtime_recognizes_port_conflict_logs() -> None:
    from whisper_subtitle.runtime.process import LocalLlamaServer

    assert LocalLlamaServer._is_port_conflict("error: Address already in use")
    assert not LocalLlamaServer._is_port_conflict("failed to load model")


def test_local_runtime_uses_a_subtitle_sized_context_window(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from whisper_subtitle.runtime.process import LocalLlamaServer

    server = LocalLlamaServer(tmp_path / "llama-server.exe", tmp_path / "model.gguf", 12345)
    assert server.context_size == 4096


def test_whisper_catalog_has_immutable_revisions() -> None:
    from whisper_subtitle.models.catalog import load_catalog

    catalog = Path(__file__).parents[2] / "resources" / "catalog" / "whisper_models.json"
    assert all(len(str(entry["revision"])) == 40 for entry in load_catalog(catalog))


def test_runtime_manager_creates_root_before_install(tmp_path: Path) -> None:
    manager = RuntimeManager(tmp_path / "missing-root")
    spec = RuntimeSpec("ffmpeg", "1", "", "", ("ffmpeg.exe",))
    with pytest.raises(RuntimeInstallError):
        manager.install_zip(spec)
    assert manager.root.is_dir()


def test_verified_download_stages_on_destination_volume(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    destination = tmp_path / "destination" / "archive.zip"
    received: dict[str, Path] = {}

    def fake_mkdtemp(*, prefix: str, dir: str) -> str:
        received["dir"] = Path(dir)
        staging = Path(dir) / ".stage"
        staging.mkdir(parents=True)
        return str(staging)

    monkeypatch.setattr(download.tempfile, "mkdtemp", fake_mkdtemp)
    monkeypatch.setattr(download, "urlopen", lambda *args, **kwargs: (__import__("io").BytesIO(b"payload")))
    monkeypatch.setattr(download, "sha256", lambda path: "f" * 64)
    download.download_verified("https://example.test/archive.zip", destination, "f" * 64)
    assert received["dir"] == destination.parent
    assert destination.read_bytes() == b"payload"
