from pathlib import Path

from whisper_subtitle.application.paths import AppPaths


def test_app_paths_create_expected_directories(tmp_path: Path) -> None:
    paths = AppPaths(tmp_path / "WhisperSubtitleStudio")
    paths.ensure()
    assert paths.settings_file.parent.is_dir()
    assert paths.database_file.parent.is_dir()
