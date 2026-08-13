from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class WordTiming:
    start_ms: int
    end_ms: int
    word: str
    probability: float | None = None


@dataclass(frozen=True)
class SubtitleSegment:
    id: int
    start_ms: int
    end_ms: int
    source_text: str
    language: str
    translated_text: str | None = None
    confidence: float | None = None
    no_speech_probability: float | None = None
    words: tuple[WordTiming, ...] = ()
    flags: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if self.id < 1 or self.start_ms < 0 or self.end_ms <= self.start_ms:
            raise ValueError("segment id and timing are invalid")
        if not self.source_text.strip():
            raise ValueError("segment text cannot be empty")

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms


@dataclass(frozen=True)
class AudioStream:
    index: int
    codec: str
    channels: int | None = None
    sample_rate: int | None = None
    language: str | None = None
    title: str | None = None
    default: bool = False


@dataclass(frozen=True)
class VideoStream:
    index: int
    codec: str
    width: int | None = None
    height: int | None = None
    frame_rate: str | None = None


@dataclass
class MediaInfo:
    path: Path
    duration_ms: int
    container: str
    audio_streams: list[AudioStream] = field(default_factory=list)
    video_streams: list[VideoStream] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self) | {"path": str(self.path)}, ensure_ascii=False, indent=2)

