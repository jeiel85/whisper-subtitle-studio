from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from whisper_subtitle.domain.models import AudioStream, MediaInfo, VideoStream
from whisper_subtitle.util.process import hidden_window_creationflags


class MediaProbeError(RuntimeError):
    pass


class MediaProbe:
    def __init__(self, executable: str | None = None) -> None:
        self.executable = executable or shutil.which("ffprobe") or "ffprobe"

    def probe(self, path: Path) -> MediaInfo:
        if not path.is_file():
            raise MediaProbeError(f"media file does not exist: {path}")
        command = [self.executable, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]
        completed = subprocess.run(command, capture_output=True, text=True, check=False,
                                   encoding="utf-8", errors="replace",
                                   creationflags=hidden_window_creationflags())
        if completed.returncode:
            raise MediaProbeError(completed.stderr.strip() or "ffprobe failed")
        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise MediaProbeError("ffprobe returned invalid JSON") from exc
        streams = payload.get("streams", [])
        audio, video = [], []
        for stream in streams:
            if stream.get("codec_type") == "audio":
                tags = stream.get("tags", {})
                audio.append(AudioStream(stream["index"], stream.get("codec_name", "unknown"),
                    stream.get("channels"), int(stream["sample_rate"]) if stream.get("sample_rate") else None,
                    tags.get("language"), tags.get("title"), stream.get("disposition", {}).get("default", 0) == 1))
            elif stream.get("codec_type") == "video":
                video.append(VideoStream(stream["index"], stream.get("codec_name", "unknown"),
                    stream.get("width"), stream.get("height"), stream.get("r_frame_rate")))
        duration = float(payload.get("format", {}).get("duration", 0) or 0)
        return MediaInfo(path, round(duration * 1000), payload.get("format", {}).get("format_name", "unknown"), audio, video)
