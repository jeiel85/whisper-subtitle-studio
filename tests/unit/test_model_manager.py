from pathlib import Path

from whisper_subtitle.models.manager import WhisperModelManager
from whisper_subtitle.util.progress import SilentProgress


def test_model_manager_downloads_pinned_snapshot(tmp_path: Path) -> None:
    catalog = tmp_path / "models.json"
    catalog.write_text(
        '[{"id":"tiny","repo":"org/tiny","revision":"1234567890123456789012345678901234567890","license":"MIT"}]',
        encoding="utf-8",
    )
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "model.bin").write_bytes(b"model")
    (snapshot / "config.json").write_text("{}", encoding="utf-8")
    (snapshot / "tokenizer.json").write_text("{}", encoding="utf-8")
    (snapshot / "vocabulary.json").write_text("{}", encoding="utf-8")
    received: dict[str, object] = {}

    def downloader(**kwargs: object) -> str:
        received.update(kwargs)
        return str(snapshot)

    result = WhisperModelManager(tmp_path / "cache", catalog, downloader).ensure("tiny")
    assert result == snapshot
    assert received["revision"] == "1234567890123456789012345678901234567890"


def test_hub_download_uses_silent_progress(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    received: dict[str, object] = {}

    def snapshot_download(**kwargs: object) -> str:
        received.update(kwargs)
        return "snapshot"

    monkeypatch.setattr("huggingface_hub.snapshot_download", snapshot_download)
    assert WhisperModelManager._hub_download(repo_id="org/model") == "snapshot"
    assert received["tqdm_class"] is SilentProgress
