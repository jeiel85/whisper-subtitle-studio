import asyncio
from pathlib import Path

from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.persistence.database import Database
from whisper_subtitle.translation.providers import (
    OpenAICompatibleTranslator,
    TranslationProviderError,
    TranslationRequest,
    validate_translations,
)
from whisper_subtitle.translation.service import TranslationService


class FakeProvider(OpenAICompatibleTranslator):
    def __init__(self) -> None:
        pass

    async def translate(self, request):  # type: ignore[no-untyped-def]
        return {int(str(item["id"])): f"번역 {item['text']}" for item in request.segments}


def test_translation_service_caches_approved_results(tmp_path: Path) -> None:
    database = Database(tmp_path / "memory.sqlite3")
    segments = [SubtitleSegment(1, 0, 1000, "hello", "en")]
    result = asyncio.run(TranslationService(FakeProvider(), database).translate(segments))
    assert result[0].translated_text == "번역 hello"
    assert database.lookup_translation("en", "ko", "hello") == "번역 hello"
    database.remember_translation("en", "ko", "hello", "번역 hello", approved=True)
    assert database.lookup_translation("en", "ko", "hello") == "번역 hello"
    database.close()


def test_single_segment_response_restores_the_requested_id() -> None:
    request = TranslationRequest("en", "ko", [{"id": 42, "text": "hello"}])
    assert validate_translations({"segments": [{"id": 1, "translation": "안녕하세요"}]}, request) == {42: "안녕하세요"}


def test_translation_service_recovers_a_renumbered_batch(tmp_path: Path) -> None:
    class RenumberingProvider:
        async def translate(self, request):  # type: ignore[no-untyped-def]
            if len(request.segments) > 1:
                raise TranslationProviderError("provider changed segment IDs or count")
            item = request.segments[0]
            return {int(str(item["id"])): f"번역 {item['text']}"}

    segments = [
        SubtitleSegment(1, 0, 1000, "one", "en"),
        SubtitleSegment(2, 1000, 2000, "two", "en"),
    ]
    result = asyncio.run(TranslationService(RenumberingProvider(), Database(tmp_path / "recovery.sqlite3")).translate(segments, review=False))
    assert [segment.translated_text for segment in result] == ["번역 one", "번역 two"]


def test_translation_service_routes_qa_issues_to_reviewer(tmp_path: Path) -> None:
    class FlakyProvider:
        def __init__(self) -> None:
            self.calls: list[str] = []

        async def translate(self, request):  # type: ignore[no-untyped-def]
            self.calls.append(request.style)
            if "reviewer" in request.style:
                return {int(str(item["id"])): f"번역 {item['text']}" for item in request.segments}
            return {int(str(item["id"])): "" for item in request.segments}

    segments = [
        SubtitleSegment(1, 0, 1000, "hello", "en"),
        SubtitleSegment(2, 1000, 2000, "world", "en"),
    ]
    service = TranslationService(FlakyProvider(), Database(tmp_path / "qa.sqlite3"))
    result = asyncio.run(service.translate(segments))
    assert [segment.translated_text for segment in result] == ["번역 hello", "번역 world"]
    assert any("reviewer" in call for call in service.provider.calls)
    assert service.last_qa_issues == []


def test_translation_service_reports_residual_qa_issues_without_failing(tmp_path: Path) -> None:
    class DroppingProvider:
        async def translate(self, request):  # type: ignore[no-untyped-def]
            return {int(str(item["id"])): "번역" for item in request.segments}

    segments = [SubtitleSegment(1, 0, 1000, "keep 100000", "en")]
    service = TranslationService(DroppingProvider(), Database(tmp_path / "qa2.sqlite3"))
    result = asyncio.run(service.translate(segments))
    assert result[0].translated_text == "번역"
    assert service.last_qa_issues == ["segment 1 lost protected token 100000"]
