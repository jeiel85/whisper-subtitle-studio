from pathlib import Path

from whisper_subtitle.translation.models import TranslationModelManager
from whisper_subtitle.util.progress import SilentProgress


def test_translation_model_downloads_fixed_revision(tmp_path: Path) -> None:
    catalog = tmp_path / "catalog.json"
    catalog.write_text(
        '[{"id":"local","repo":"org/model","revision":"1234567890123456789012345678901234567890","filename":"model.gguf","license":"MIT"}]',
        encoding="utf-8",
    )
    model = tmp_path / "model.gguf"
    model.write_bytes(b"GGUF")
    kwargs: dict[str, object] = {}

    def download(**received: object) -> str:
        kwargs.update(received)
        return str(model)

    assert TranslationModelManager(tmp_path / "cache", catalog, download).ensure("local") == model
    assert kwargs["revision"] == "1234567890123456789012345678901234567890"


def test_translation_hub_download_uses_silent_progress(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    received: dict[str, object] = {}

    def download(**kwargs: object) -> str:
        received.update(kwargs)
        return "model.gguf"

    monkeypatch.setattr("huggingface_hub.hf_hub_download", download)
    assert TranslationModelManager._hub_download(repo_id="org/model", filename="model.gguf") == "model.gguf"
    assert received["tqdm_class"] is SilentProgress
