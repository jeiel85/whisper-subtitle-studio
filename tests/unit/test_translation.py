from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.translation.pipeline import GlossaryEntry, TranslationQA, build_chunks


def test_chunks_keep_context_and_ids() -> None:
    segments = [SubtitleSegment(i, i * 1000, i * 1000 + 900, f"text {i}", "en") for i in range(1, 6)]
    chunks = build_chunks(segments, chunk_size=2, context_size=1)
    assert [s.id for s in chunks[1].segments] == [3, 4]
    assert chunks[1].context_before[0].id == 2


def test_qa_checks_glossary_and_tokens() -> None:
    source = [SubtitleSegment(1, 0, 1000, "Use OpenCode 2", "en")]
    translated = [SubtitleSegment(1, 0, 1000, "Use OpenCode 2", "en", "OpenCode 2 사용")]
    assert TranslationQA().validate(source, translated, [GlossaryEntry("OpenCode", "OpenCode")]) == []

