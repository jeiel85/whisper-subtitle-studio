from pathlib import Path

from whisper_subtitle.media.scanner import MediaScanner


def test_scanner_excludes_hidden_files_by_default(tmp_path: Path) -> None:
    (tmp_path / "video.mp4").write_bytes(b"x")
    (tmp_path / ".hidden.mp4").write_bytes(b"x")
    nested = tmp_path / ".private"
    nested.mkdir()
    (nested / "clip.wav").write_bytes(b"x")
    assert MediaScanner().scan(tmp_path) == [tmp_path / "video.mp4"]
    assert len(MediaScanner().scan(tmp_path, include_hidden=True)) == 3


def test_scanner_can_limit_to_top_level_video(tmp_path: Path) -> None:
    (tmp_path / "video.mp4").write_bytes(b"x")
    child = tmp_path / "child"
    child.mkdir()
    (child / "clip.wav").write_bytes(b"x")
    assert MediaScanner().scan(tmp_path, recursive=False, include_audio=False) == [tmp_path / "video.mp4"]
