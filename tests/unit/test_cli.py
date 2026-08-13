from pathlib import Path

from whisper_subtitle.media.scanner import MediaScanner


def test_cli_folder_scanner_filters_non_media(tmp_path: Path) -> None:
    (tmp_path / "clip.wav").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("not media", encoding="utf-8")
    assert MediaScanner().scan(tmp_path, recursive=False) == [tmp_path / "clip.wav"]
