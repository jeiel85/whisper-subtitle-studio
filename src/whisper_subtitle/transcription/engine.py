from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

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


@dataclass(frozen=True)
class TranscriptionResult:
    language: str
    segments: list[SubtitleSegment]


class TranscriptionError(RuntimeError):
    pass


class FasterWhisperEngine:
    def transcribe(self, path: Path, options: TranscriptionOptions) -> TranscriptionResult:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise TranscriptionError("faster-whisper is not installed; install the [stt] extra") from exc
        requested_device = "cuda" if options.device in ("auto", "cuda", "gpu") else "cpu"
        candidates = [requested_device] if requested_device == "cpu" else ["cuda", "cpu"]
        try:
            model = None
            model_error: Exception | None = None
            for device in candidates:
                compute = options.compute_type
                if compute == "auto":
                    compute = "float16" if device == "cuda" else "int8"
                try:
                    model = WhisperModel(
                        options.model,
                        device=device,
                        compute_type=compute,
                        download_root=str(options.download_root) if options.download_root else None,
                    )
                    break
                except Exception as exc:  # noqa: BLE001 - third-party runtime exposes varied initialization errors
                    model_error = exc
            if model is None:
                raise TranscriptionError(f"could not initialize CPU or GPU inference: {model_error}")
            segments, info = model.transcribe(str(path), language=None if options.language == "auto" else options.language,
                vad_filter=options.vad_filter, word_timestamps=options.word_timestamps)
            result: list[SubtitleSegment] = []
            for index, item in enumerate(segments, 1):
                words = tuple(WordTiming(round(word.start * 1000), round(word.end * 1000), word.word, word.probability)
                              for word in (item.words or []))
                flags = set()
                if item.no_speech_prob is not None and item.no_speech_prob > 0.8:
                    flags.add("needs_review")
                result.append(SubtitleSegment(index, round(item.start * 1000), round(item.end * 1000), item.text,
                    info.language, confidence=getattr(item, "avg_logprob", None),
                    no_speech_probability=item.no_speech_prob, words=words, flags=frozenset(flags)))
            return TranscriptionResult(info.language, post_process(result))
        except Exception as exc:
            raise TranscriptionError(f"transcription failed: {exc}") from exc
