import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.skipif(os.environ.get("RUN_WHISPER_E2E") != "1", reason="model-download E2E is opt-in")
def test_cli_transcription_creates_srt(tmp_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg is unavailable")
    media = tmp_path / "silence.wav"
    output = tmp_path / "out"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "1", str(media)], check=True, capture_output=True)
    subprocess.run([sys.executable, "-m", "whisper_subtitle", "transcribe", str(media), "--model", "tiny", "--language", "en", "--device", "cpu", "--output-dir", str(output)], check=True)
    assert (output / "silence.en.srt").is_file()
