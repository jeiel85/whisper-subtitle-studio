from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from whisper_subtitle.util.progress import progress_class


class TranslationModelError(RuntimeError):
    pass


class TranslationModelManager:
    """Downloads a catalog-pinned GGUF model without resolving a moving branch."""

    def __init__(self, root: Path, catalog_path: Path, downloader: Callable[..., str] | None = None) -> None:
        self.root, self.catalog_path, self._downloader = root, catalog_path, downloader

    def ensure(self, model_id: str, progress_callback: Callable[[float], None] | None = None) -> Path:
        entries = json.loads(self.catalog_path.read_text(encoding="utf-8"))
        try:
            entry = next(item for item in entries if item["id"] == model_id)
        except StopIteration as exc:
            raise TranslationModelError(f"unknown translation model: {model_id}") from exc
        if not entry.get("revision") or not entry.get("filename") or not entry.get("license"):
            raise TranslationModelError(f"translation model catalog is incomplete: {model_id}")
        try:
            downloader = self._downloader or self._hub_download
            downloaded = downloader(
                repo_id=str(entry["repo"]), filename=str(entry["filename"]),
                revision=str(entry["revision"]), cache_dir=str(self.root), progress_callback=progress_callback,
            )
        except Exception as exc:
            raise TranslationModelError(f"translation model download failed: {exc}") from exc
        path = Path(downloaded)
        if not path.is_file() or path.suffix.lower() != ".gguf":
            raise TranslationModelError("translation model download is incomplete")
        return path

    @staticmethod
    def _hub_download(**kwargs: Any) -> str:
        from huggingface_hub import hf_hub_download

        callback = kwargs.pop("progress_callback", None)
        return str(hf_hub_download(**kwargs, tqdm_class=progress_class(callback)))
