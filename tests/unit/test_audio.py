import pytest

from whisper_subtitle.domain.models import AudioStream
from whisper_subtitle.media.audio import AudioExtractionError, choose_audio_stream, extract_pcm


def test_selects_default_then_language_then_first() -> None:
    streams = [AudioStream(1, "aac", language="ja"), AudioStream(2, "aac", language="en", default=True)]
    assert choose_audio_stream(streams, "ja").index == 2
    assert choose_audio_stream([AudioStream(1, "aac", language="ja"), AudioStream(2, "aac", language="en")], "en").index == 2


def test_rejects_invalid_partial_audio_range(tmp_path) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(AudioExtractionError, match="invalid audio extraction range"):
        extract_pcm("ffmpeg", tmp_path / "missing.mp4", AudioStream(0, "aac"), tmp_path / "clip.wav", 10, 10)
