from pathlib import Path

from whisper_subtitle.models.manager import WhisperModelManager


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
    received: dict[str, object] = {}

    def downloader(**kwargs: object) -> str:
        received.update(kwargs)
        return str(snapshot)

    result = WhisperModelManager(tmp_path / "cache", catalog, downloader).ensure("tiny")
    assert result == snapshot
    assert received["revision"] == "1234567890123456789012345678901234567890"
