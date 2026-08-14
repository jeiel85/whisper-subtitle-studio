from __future__ import annotations

import ctypes
import sys
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from time import sleep

from whisper_subtitle.domain.models import SubtitleSegment, WordTiming
from whisper_subtitle.subtitle.format import post_process


@dataclass(frozen=True)
class TranscriptionOptions:
    model: str = "small"
    language: str = "auto"
    device: str = "auto"
    compute_type: str = "auto"
    vad_filter: bool = True
    word_timestamps: bool = True
    download_root: Path | None = None
    model_path: Path | None = None
    cancel_event: Event | None = None
    pause_event: Event | None = None
    progress_callback: Callable[[float], None] | None = None
    duration_ms: int | None = None
    audio_stream_index: int | None = None


@dataclass(frozen=True)
class TranscriptionResult:
    language: str
    segments: list[SubtitleSegment]
    device: str = "unknown"


class TranscriptionError(RuntimeError):
    pass


class TranscriptionCancelled(TranscriptionError):
    pass


class TranscriptionEngine(ABC):
    @abstractmethod
    def transcribe(self, path: Path, options: TranscriptionOptions) -> TranscriptionResult:
        raise NotImplementedError


class FasterWhisperEngine(TranscriptionEngine):
    def transcribe(self, path: Path, options: TranscriptionOptions) -> TranscriptionResult:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise TranscriptionError("faster-whisper is not installed; install the [stt] extra") from exc
        requested_device = "cuda" if options.device in ("auto", "cuda", "gpu") else "cpu"
        if requested_device == "cuda" and not self._cuda_runtime_available():
            requested_device = "cpu"
        candidates = [requested_device] if requested_device == "cpu" else ["cuda", "cpu"]
        model_error: Exception | None = None
        for device in candidates:
            try:
                compute = options.compute_type
                if compute == "auto":
                    compute = "float16" if device == "cuda" else "int8"
                model = WhisperModel(
                    str(options.model_path or options.model), device=device, compute_type=compute,
                    download_root=str(options.download_root) if options.download_root else None,
                )
                segments, info = model.transcribe(
                    str(path), language=None if options.language == "auto" else options.language,
                    vad_filter=options.vad_filter, word_timestamps=options.word_timestamps,
                )
                result: list[SubtitleSegment] = []
                for index, item in enumerate(segments, 1):
                    self._await_control(options)
                    words = tuple(WordTiming(round(word.start * 1000), round(word.end * 1000), word.word, word.probability)
                                  for word in (item.words or []))
                    flags = {"needs_review"} if item.no_speech_prob is not None and item.no_speech_prob > 0.8 else set()
                    result.append(SubtitleSegment(index, round(item.start * 1000), round(item.end * 1000), item.text,
                        info.language, confidence=getattr(item, "avg_logprob", None),
                        no_speech_probability=item.no_speech_prob, words=words, flags=frozenset(flags)))
                    if options.progress_callback and options.duration_ms:
                        options.progress_callback(min(0.99, item.end / (options.duration_ms / 1000)))
                if options.progress_callback:
                    options.progress_callback(1.0)
                return TranscriptionResult(info.language, post_process(result), device)
            except TranscriptionCancelled:
                raise
            except Exception as exc:  # noqa: BLE001 - CUDA libraries can fail during inference, not only loading
                model_error = exc
                if device == "cpu":
                    break
        raise TranscriptionError(f"could not initialize CPU or GPU inference: {model_error}") from model_error

    @staticmethod
    def _await_control(options: TranscriptionOptions) -> None:
        if options.cancel_event and options.cancel_event.is_set():
            raise TranscriptionCancelled("transcription cancelled by user")
        while options.pause_event and options.pause_event.is_set():
            if options.cancel_event and options.cancel_event.is_set():
                raise TranscriptionCancelled("transcription cancelled by user")
            sleep(0.1)

    @staticmethod
    def _cuda_runtime_available() -> bool:
        """Avoid a CUDA inference hang when CTranslate2's required runtime DLL is absent."""
        if sys.platform != "win32":
            return True
        try:
            ctypes.WinDLL("cublas64_12.dll")
        except OSError:
            return False
        return True


class OpenAIWhisperEngine(TranscriptionEngine):
    """Compatibility adapter for openai-whisper installations."""

    def transcribe(self, path: Path, options: TranscriptionOptions) -> TranscriptionResult:
        try:
            import whisper
        except ImportError as exc:
            raise TranscriptionError("openai-whisper is not installed; install the compatibility extra") from exc
        try:
            model = whisper.load_model(options.model, download_root=str(options.download_root) if options.download_root else None)
            result = model.transcribe(str(path), language=None if options.language == "auto" else options.language, word_timestamps=options.word_timestamps)
            language = str(result.get("language", options.language))
            segments = [SubtitleSegment(index, round(float(item["start"]) * 1000), round(float(item["end"]) * 1000), str(item["text"]), language) for index, item in enumerate(result["segments"], 1)]
            return TranscriptionResult(language, post_process(segments), "unknown")
        except Exception as exc:
            raise TranscriptionError(f"openai-whisper transcription failed: {exc}") from exc
