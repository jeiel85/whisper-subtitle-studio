import shutil
import subprocess
from pathlib import Path

import pytest

from whisper_subtitle.media.probe import MediaProbe


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, reason="FFmpeg is not installed")
def test_probe_generated_wav(tmp_path: Path) -> None:
    media = tmp_path / "tone.wav"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", str(media)], check=True, capture_output=True)
    info = MediaProbe().probe(media)
    assert info.duration_ms >= 900
    assert len(info.audio_streams) == 1
