from pathlib import Path

from whisper_subtitle.translation.models import TranslationModelManager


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
