from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.persistence.database import Database
from whisper_subtitle.translation.pipeline import (
    GlossaryEntry,
    TranslationQA,
    build_chunks,
    select_for_review,
)


def test_chunks_keep_context_and_ids() -> None:
    segments = [SubtitleSegment(i, i * 1000, i * 1000 + 900, f"text {i}", "en") for i in range(1, 6)]
    chunks = build_chunks(segments, chunk_size=2, context_size=1)
    assert [s.id for s in chunks[1].segments] == [3, 4]
    assert chunks[1].context_before[0].id == 2


def test_qa_checks_glossary_and_tokens() -> None:
    source = [SubtitleSegment(1, 0, 1000, "Use OpenCode 2", "en")]
    translated = [SubtitleSegment(1, 0, 1000, "Use OpenCode 2", "en", "OpenCode 2 사용")]
    assert TranslationQA().validate(source, translated, [GlossaryEntry("OpenCode", "OpenCode")]) == []


def test_translation_memory_round_trip(tmp_path) -> None:
    database = Database(tmp_path / "studio.sqlite3")
    database.remember_translation("en", "ko", "hello", "안녕하세요")
    assert database.lookup_translation("en", "ko", "hello") == "안녕하세요"
    database.close()


def test_glossary_crud(tmp_path) -> None:
    database = Database(tmp_path / "glossary.sqlite3")
    database.add_glossary("en", "ko", "grace", "은혜")
    rows = database.glossary_rows("en", "ko")
    assert rows[0]["target_term"] == "은혜"
    database.delete_glossary(int(rows[0]["id"]))
    assert database.glossary_rows("en", "ko") == []
    database.close()


def test_selective_reviewer_flags_short_low_confidence_segment() -> None:
    source = [SubtitleSegment(1, 0, 1000, "hello", "en", confidence=-2.0)]
    translated = [SubtitleSegment(1, 0, 1000, "hello", "en", "안녕하세요")]
    assert select_for_review(source, translated) == [1]


def test_translation_service_selectively_reviews_flagged_segments(tmp_path) -> None:
    class ReviewerProvider:
        def __init__(self) -> None:
            self.styles: list[str] = []

        async def translate(self, request):  # type: ignore[no-untyped-def]
            self.styles.append(request.style)
            return {int(str(item["id"])): "검토 번역" for item in request.segments}

    source = [SubtitleSegment(1, 0, 1000, "hello", "en", confidence=-2.0)]
    provider = ReviewerProvider()
    import asyncio

    from whisper_subtitle.translation.service import TranslationService

    result = asyncio.run(TranslationService(provider, Database(tmp_path / "review.sqlite3")).translate(source))
    assert result[0].translated_text == "검토 번역"
    assert any("reviewer:" in style for style in provider.styles)
