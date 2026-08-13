from __future__ import annotations

import subprocess
from pathlib import Path

from whisper_subtitle.domain.models import AudioStream


class AudioExtractionError(RuntimeError):
    pass


def choose_audio_stream(streams: list[AudioStream], preferred_language: str | None = None) -> AudioStream:
    if not streams:
        raise AudioExtractionError("media has no usable audio stream")
    defaults = [stream for stream in streams if stream.default]
    if defaults:
        return defaults[0]
    if preferred_language:
        language_matches = [stream for stream in streams if stream.language == preferred_language]
        if language_matches:
            return language_matches[0]
    return streams[0]


def extract_pcm(ffmpeg: str, source: Path, stream: AudioStream, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    command = [ffmpeg, "-y", "-i", str(source), "-map", f"0:{stream.index}", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(destination)]
    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode or not destination.is_file() or destination.stat().st_size == 0:
        raise AudioExtractionError(completed.stderr.strip() or "FFmpeg audio extraction failed")
    return destination
