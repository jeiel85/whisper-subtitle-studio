from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.subtitle.format import post_process, split_segment
from whisper_subtitle.subtitle.io import render, timestamp


def test_timestamp_and_srt() -> None:
    segment = SubtitleSegment(1, 0, 1250, "Hello", "en")
    assert timestamp(1250) == "00:00:01,250"
    assert "00:00:00,000 --> 00:00:01,250" in render([segment], "srt")


def test_split_preserves_bounds() -> None:
    segment = SubtitleSegment(1, 0, 3000, "one two three four five six seven eight nine", "en")
    parts = split_segment(segment, max_chars=15)
    assert parts[0].start_ms == 0 and parts[-1].end_ms == 3000
    assert " ".join(part.source_text for part in parts).split() == segment.source_text.split()


def test_post_process_marks_hard_to_read_segments() -> None:
    segment = SubtitleSegment(1, 0, 800, "This subtitle is deliberately too long to read at a comfortable speed", "en")
    processed = post_process([segment])
    assert {"needs_review", "high_reading_speed"} <= processed[0].flags
