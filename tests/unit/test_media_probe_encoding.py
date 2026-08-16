import json
import subprocess
from pathlib import Path

import pytest

from whisper_subtitle.media.probe import MediaProbe, MediaProbeError


def _ffprobe_payload() -> dict[str, object]:
    return {
        "format": {"duration": "42.5", "format_name": "matroska"},
        "streams": [{
            "index": 0, "codec_type": "audio", "codec_name": "aac", "channels": 2,
            "sample_rate": "48000", "tags": {"language": "jpn", "title": "本郷愛のテスト"},
        }],
    }


def test_probe_decodes_utf8_metadata_instead_of_system_locale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """ffprobe emits UTF-8 (e.g. Japanese tags). On a cp949 locale Windows without an explicit
    encoding this crashed with UnicodeDecodeError, killing the transcription worker silently."""
    payload = json.dumps(_ffprobe_payload(), ensure_ascii=False).encode("utf-8").decode("utf-8")
    captured: dict[str, object] = {}

    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        captured.update(kwargs)
        return subprocess.CompletedProcess(args, 0, stdout=payload, stderr="")

    monkeypatch.setattr("whisper_subtitle.media.probe.subprocess.run", fake_run)
    media = tmp_path / "video.mkv"
    media.write_bytes(b"fake container")
    info = MediaProbe("ffprobe.exe").probe(media)
    assert info.duration_ms == 42500
    assert info.audio_streams[0].language == "jpn"
    assert info.audio_streams[0].title == "本郷愛のテスト"
    assert captured["encoding"] == "utf-8"
    assert captured["errors"] == "replace"


def test_probe_invalid_json_reports_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, stdout="not json", stderr="")

    monkeypatch.setattr("whisper_subtitle.media.probe.subprocess.run", fake_run)
    with pytest.raises(MediaProbeError):
        MediaProbe("ffprobe.exe").probe(tmp_path / "video.mkv")
