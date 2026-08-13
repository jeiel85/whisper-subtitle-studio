from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from whisper_subtitle.domain.models import SubtitleSegment


def timestamp(ms: int, vtt: bool = False) -> str:
    hours, remainder = divmod(ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    separator = "." if vtt else ","
    return f"{hours:02}:{minutes:02}:{seconds:02}{separator}{millis:03}"


def render(segments: list[SubtitleSegment], fmt: str) -> str:
    if fmt == "json":
        return json.dumps([segment_to_dict(s) for s in segments], ensure_ascii=False, indent=2) + "\n"
    if fmt == "txt":
        return "\n".join(s.source_text for s in segments) + "\n"
    lines = ["WEBVTT\n"] if fmt == "vtt" else []
    for number, segment in enumerate(segments, 1):
        if fmt == "srt":
            lines.append(f"{number}\n")
        lines.append(f"{timestamp(segment.start_ms, fmt == 'vtt')} --> {timestamp(segment.end_ms, fmt == 'vtt')}\n")
        lines.append(f"{segment.translated_text or segment.source_text}\n\n")
    return "".join(lines)


def segment_to_dict(segment: SubtitleSegment) -> dict[str, object]:
    return {"id": segment.id, "start_ms": segment.start_ms, "end_ms": segment.end_ms,
            "source_text": segment.source_text, "language": segment.language,
            "translated_text": segment.translated_text, "confidence": segment.confidence,
            "no_speech_probability": segment.no_speech_probability,
            "words": [word.__dict__ for word in segment.words], "flags": sorted(segment.flags)}


def write_subtitles(path: Path, segments: list[SubtitleSegment], fmt: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
            file.write(render(segments, fmt))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise

