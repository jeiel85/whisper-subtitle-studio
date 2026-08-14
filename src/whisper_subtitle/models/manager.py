from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from whisper_subtitle.models.catalog import CatalogError, load_catalog
from whisper_subtitle.util.progress import progress_class


class ModelInstallError(RuntimeError):
    pass


class WhisperModelManager:
    """Downloads Whisper model snapshots by immutable catalog revision."""

    def __init__(
        self, cache_root: Path, catalog_path: Path,
        downloader: Callable[..., str] | None = None,
    ) -> None:
        self.cache_root, self.catalog_path = cache_root, catalog_path
        self._downloader = downloader

    def ensure(self, model_id: str, progress_callback: Callable[[float], None] | None = None) -> Path:
        try:
            entry = next(item for item in load_catalog(self.catalog_path) if item["id"] == model_id)
        except StopIteration as exc:
            raise ModelInstallError(f"unknown Whisper model: {model_id}") from exc
        except CatalogError as exc:
            raise ModelInstallError(str(exc)) from exc
        try:
            downloader = self._downloader or self._hub_download
            path = downloader(
                repo_id=str(entry["repo"]), revision=str(entry["revision"]),
                cache_dir=str(self.cache_root), allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"],
                progress_callback=progress_callback,
            )
        except Exception as exc:
            raise ModelInstallError(f"Whisper model download failed: {exc}") from exc
        result = Path(path)
        if not (result / "model.bin").is_file() or not (result / "config.json").is_file():
            raise ModelInstallError("Whisper model snapshot is incomplete")
        return result

    @staticmethod
    def _hub_download(**kwargs: Any) -> str:
        from huggingface_hub import snapshot_download

        callback = kwargs.pop("progress_callback", None)
        return str(snapshot_download(**kwargs, tqdm_class=progress_class(callback)))
