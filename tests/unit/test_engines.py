from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest

from whisper_subtitle.transcription.engine import (
    FasterWhisperEngine,
    OpenAIWhisperEngine,
    TranscriptionCancelled,
    TranscriptionError,
    TranscriptionOptions,
)


def test_openai_adapter_gives_actionable_error_when_dependency_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(__import__("sys").modules, "whisper", None)
    with pytest.raises(TranscriptionError, match="openai-whisper"):
        OpenAIWhisperEngine().transcribe(Path("media.wav"), TranscriptionOptions())


def test_faster_whisper_control_honors_cancellation() -> None:
    cancelled = Event()
    cancelled.set()
    with pytest.raises(TranscriptionCancelled):
        FasterWhisperEngine._await_control(TranscriptionOptions(cancel_event=cancelled))


def test_transcription_result_records_actual_device() -> None:
    from whisper_subtitle.transcription.engine import TranscriptionResult

    assert TranscriptionResult("en", [], "cuda").device == "cuda"


def test_faster_whisper_falls_back_to_cpu_when_cuda_initialization_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts: list[str] = []

    class FakeModel:
        def __init__(self, _model: str, device: str, **_kwargs: object) -> None:
            attempts.append(device)
            if device == "cuda":
                raise RuntimeError("CUDA unavailable")

        def transcribe(self, *_args: object, **_kwargs: object):  # type: ignore[no-untyped-def]
            return iter(()), SimpleNamespace(language="en")

    monkeypatch.setitem(__import__("sys").modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(FasterWhisperEngine, "_cuda_runtime_available", staticmethod(lambda: True))
    result = FasterWhisperEngine().transcribe(Path("silence.wav"), TranscriptionOptions(device="cuda"))
    assert attempts == ["cuda", "cpu"]
    assert result.device == "cpu"


def test_faster_whisper_skips_cuda_when_runtime_dll_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts: list[str] = []

    class FakeModel:
        def __init__(self, _model: str, device: str, **_kwargs: object) -> None:
            attempts.append(device)

        def transcribe(self, *_args: object, **_kwargs: object):  # type: ignore[no-untyped-def]
            return iter(()), SimpleNamespace(language="en")

    monkeypatch.setitem(__import__("sys").modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(FasterWhisperEngine, "_cuda_runtime_available", staticmethod(lambda: False))
    result = FasterWhisperEngine().transcribe(Path("silence.wav"), TranscriptionOptions(device="auto"))
    assert attempts == ["cpu"]
    assert result.device == "cpu"


def test_faster_whisper_falls_back_to_cpu_when_cuda_inference_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts: list[str] = []

    class FakeModel:
        def __init__(self, _model: str, device: str, **_kwargs: object) -> None:
            self.device = device
            attempts.append(device)

        def transcribe(self, *_args: object, **_kwargs: object):  # type: ignore[no-untyped-def]
            if self.device == "cuda":
                raise RuntimeError("cublas64_12.dll is not found")
            return iter(()), SimpleNamespace(language="en")

    monkeypatch.setitem(__import__("sys").modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeModel))
    monkeypatch.setattr(FasterWhisperEngine, "_cuda_runtime_available", staticmethod(lambda: True))
    result = FasterWhisperEngine().transcribe(Path("silence.wav"), TranscriptionOptions(device="cuda"))
    assert attempts == ["cuda", "cpu"]
    assert result.device == "cpu"
