from pathlib import Path

from whisper_subtitle.application.paths import AppPaths
from whisper_subtitle.application.service import SubtitleApplication
from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.persistence.project import SubtitleProject, project_path
from whisper_subtitle.transcription.engine import TranscriptionOptions


def test_transcription_skips_an_existing_project_before_loading_runtime(tmp_path: Path) -> None:
    source = tmp_path / "clip.mp4"
    output_dir = tmp_path / "out"
    output_dir.mkdir()
    SubtitleProject(source, "en", [SubtitleSegment(1, 0, 1000, "hello", "en")]).save(project_path(source, output_dir))
    application = SubtitleApplication(AppPaths(tmp_path / "app"))
    stages: list[str] = []

    assert application.transcribe(source, output_dir, TranscriptionOptions(), stage_callback=stages.append) == []
    assert stages == ["기존 자막 프로젝트가 있어 재생성하지 않고 건너뜀"]
