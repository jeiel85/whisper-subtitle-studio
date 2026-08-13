from pathlib import Path

import pytest

from whisper_subtitle.transcription.engine import (
    OpenAIWhisperEngine,
    TranscriptionError,
    TranscriptionOptions,
)


def test_openai_adapter_gives_actionable_error_when_dependency_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(__import__("sys").modules, "whisper", None)
    with pytest.raises(TranscriptionError, match="openai-whisper"):
        OpenAIWhisperEngine().transcribe(Path("media.wav"), TranscriptionOptions())
