from __future__ import annotations

import re
from dataclasses import replace

from whisper_subtitle.domain.models import SubtitleSegment


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u200b", "").strip())


def post_process(segments: list[SubtitleSegment], *, min_duration_ms: int = 700,
                 max_duration_ms: int = 7000, min_gap_ms: int = 80,
                 max_chars_per_second: float = 18.0) -> list[SubtitleSegment]:
    result: list[SubtitleSegment] = []
    for segment in segments:
        start = max(0, segment.start_ms)
        end = max(start + min_duration_ms, min(segment.end_ms, start + max_duration_ms))
        if result and start < result[-1].end_ms + min_gap_ms:
            start = result[-1].end_ms + min_gap_ms
            if end <= start:
                end = start + min_duration_ms
        text = normalize_text(segment.source_text)
        flags = set(segment.flags)
        if segment.no_speech_probability is not None and segment.no_speech_probability > 0.8:
            flags.add("needs_review")
            flags.add("high_no_speech")
        if len(text) / max(0.001, (end - start) / 1000) > max_chars_per_second:
            flags.add("needs_review")
            flags.add("high_reading_speed")
        if len(text) > 84:
            flags.add("needs_review")
            flags.add("long_text")
        result.append(replace(segment, start_ms=start, end_ms=end, source_text=text, flags=frozenset(flags)))
    return [replace(segment, id=index) for index, segment in enumerate(result, 1)]


def split_segment(segment: SubtitleSegment, max_chars: int = 42) -> list[SubtitleSegment]:
    text = normalize_text(segment.source_text)
    if len(text) <= max_chars:
        return [replace(segment, source_text=text)]
    words = text.split()
    chunks: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > max_chars:
            chunks.append(current)
            current = word
        else:
            current = candidate
    if current:
        chunks.append(current)
    step = max(1, segment.duration_ms // len(chunks))
    return [replace(segment, id=segment.id + index, start_ms=segment.start_ms + index * step,
                    end_ms=segment.start_ms + (index + 1) * step if index < len(chunks) - 1 else segment.end_ms,
                    source_text=chunk) for index, chunk in enumerate(chunks)]
