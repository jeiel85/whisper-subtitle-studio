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


@pytest.mark.skipif(os.environ.get("RUN_WHISPER_E2E") != "1", reason="model-download E2E is opt-in")
def test_cli_recursive_folder_skips_non_media(tmp_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg is unavailable")
    media_root = tmp_path / "media"
    nested = media_root / "nested"
    nested.mkdir(parents=True)
    for destination in (media_root / "first.wav", nested / "second.wav"):
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-t", "1", str(destination)],
            check=True, capture_output=True,
        )
    (media_root / "notes.txt").write_text("not media", encoding="utf-8")
    output = tmp_path / "out"
    subprocess.run(
        [sys.executable, "-m", "whisper_subtitle", "transcribe", str(media_root), "--recursive", "--model", "tiny",
         "--language", "en", "--device", "cpu", "--output-dir", str(output)],
        check=True,
    )
    assert (output / "first.en.srt").is_file()
    assert (output / "second.en.srt").is_file()
