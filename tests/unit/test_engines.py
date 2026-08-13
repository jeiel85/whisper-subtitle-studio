from pathlib import Path
from threading import Event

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
