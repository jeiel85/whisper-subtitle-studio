from whisper_subtitle.domain.models import AudioStream
from whisper_subtitle.media.audio import choose_audio_stream


def test_selects_default_then_language_then_first() -> None:
    streams = [AudioStream(1, "aac", language="ja"), AudioStream(2, "aac", language="en", default=True)]
    assert choose_audio_stream(streams, "ja").index == 2
    assert choose_audio_stream([AudioStream(1, "aac", language="ja"), AudioStream(2, "aac", language="en")], "en").index == 2
