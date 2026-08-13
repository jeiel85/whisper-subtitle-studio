import asyncio
from pathlib import Path

from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.persistence.database import Database
from whisper_subtitle.translation.providers import OpenAICompatibleTranslator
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
    assert database.lookup_translation("en", "ko", "hello") is None
    database.remember_translation("en", "ko", "hello", "번역 hello", approved=True)
    assert database.lookup_translation("en", "ko", "hello") == "번역 hello"
    database.close()
