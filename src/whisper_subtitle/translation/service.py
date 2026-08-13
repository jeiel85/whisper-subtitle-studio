from __future__ import annotations

from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.persistence.database import Database
from whisper_subtitle.translation.pipeline import (
    GlossaryEntry,
    TranslationQA,
    attach_translations,
    build_chunks,
    select_for_review,
)
from whisper_subtitle.translation.providers import TranslationProvider, TranslationRequest


class TranslationService:
    def __init__(self, provider: TranslationProvider, database: Database) -> None:
        self.provider, self.database = provider, database

    async def translate(
        self,
        segments: list[SubtitleSegment],
        target_language: str = "ko",
        style: str = "natural",
        review: bool = True,
    ) -> list[SubtitleSegment]:
        if not segments:
            return []
        source_language = segments[0].language
        glossary = [GlossaryEntry(str(row["source_term"]), str(row["target_term"]), bool(row["case_sensitive"]))
                    for row in self.database.active_glossary(source_language, target_language)]
        translations: dict[int, str] = {}
        misses: list[SubtitleSegment] = []
        for segment in segments:
            cached = self.database.lookup_translation(source_language, target_language, segment.source_text)
            if cached:
                translations[segment.id] = cached
            else:
                misses.append(segment)
        for chunk in build_chunks(misses):
            request = TranslationRequest(source_language, target_language,
                [{"id": item.id, "text": item.source_text} for item in chunk.segments], style)
            translations.update(await self.provider.translate(request))
        translated = attach_translations(segments, translations, glossary)
        qa = TranslationQA()
        reviewer_ids = select_for_review(segments, translated)
        if review and reviewer_ids:
            candidates = [segment for segment in segments if segment.id in reviewer_ids]
            for chunk in build_chunks(candidates):
                request = TranslationRequest(
                    source_language,
                    target_language,
                    [{"id": item.id, "text": item.source_text} for item in chunk.segments],
                    f"{style}; reviewer: correct meaning, naturalness, protected tokens and glossary compliance",
                )
                translations.update(await self.provider.translate(request))
            translated = attach_translations(segments, translations, glossary)
        errors = qa.validate(segments, translated, glossary)
        if errors:
            raise ValueError("translation QA failed: " + "; ".join(errors))
        for source, translated_segment in zip(segments, translated):
            self.database.remember_translation(
                source_language,
                target_language,
                source.source_text,
                translated_segment.translated_text or "",
                approved=False,
            )
        return translated
