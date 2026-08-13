import asyncio
import json
from pathlib import Path

from whisper_subtitle.application.paths import AppPaths
from whisper_subtitle.application.service import SubtitleApplication
from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.persistence.project import SubtitleProject
from whisper_subtitle.translation.providers import OpenAICompatibleTranslator


class Provider(OpenAICompatibleTranslator):
    def __init__(self) -> None:
        pass

    async def translate(self, request):  # type: ignore[no-untyped-def]
        return {int(str(item["id"])): f"번역 {item['text']}" for item in request.segments}


def test_translation_writes_qa_reviewer_output(tmp_path: Path) -> None:
    paths = AppPaths(tmp_path / "app")
    project_path = tmp_path / "clip.subtitle-project.json"
    SubtitleProject(Path("clip.mp4"), "en", [SubtitleSegment(1, 0, 1000, "hello", "en")]).save(project_path)
    asyncio.run(SubtitleApplication(paths).translate_project(project_path, Provider()))
    report = json.loads((tmp_path / "clip.subtitle-project.ko.qa.json").read_text(encoding="utf-8"))
    assert report["score"] >= 0
    assert "review_segment_ids" in report
