from pathlib import Path

from whisper_subtitle.__main__ import build_parser
from whisper_subtitle.media.scanner import MediaScanner


def test_cli_folder_scanner_filters_non_media(tmp_path: Path) -> None:
    (tmp_path / "clip.wav").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("not media", encoding="utf-8")
    assert MediaScanner().scan(tmp_path, recursive=False) == [tmp_path / "clip.wav"]


def test_cli_prepare_accepts_managed_runtime_options() -> None:
    parsed = build_parser().parse_args(["prepare", "--ffmpeg", "--whisper-model", "tiny"])
    assert parsed.ffmpeg is True
    assert parsed.whisper_model == "tiny"
