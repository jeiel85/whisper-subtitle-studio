from __future__ import annotations

from collections.abc import Callable

from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.persistence.database import Database
from whisper_subtitle.translation.pipeline import (
    GlossaryEntry,
    TranslationQA,
    attach_translations,
    build_chunks,
    select_for_review,
)
from whisper_subtitle.translation.providers import (
    TranslationProvider,
    TranslationProviderError,
    TranslationRequest,
)


class TranslationService:
    def __init__(self, provider: TranslationProvider, database: Database) -> None:
        self.provider, self.database = provider, database
        self.last_qa_issues: list[str] = []

    async def translate(
        self,
        segments: list[SubtitleSegment],
        target_language: str = "ko",
        style: str = "natural",
        review: bool = True,
        progress_callback: Callable[[str, float], None] | None = None,
    ) -> list[SubtitleSegment]:
        if not segments:
            return []
        report = progress_callback or (lambda _stage, _value: None)
        report("번역 캐시와 용어집 확인 중", 0.0)
        source_language = segments[0].language
        glossary = [GlossaryEntry(str(row["source_term"]), str(row["target_term"]), bool(row["case_sensitive"]))
                    for row in self.database.active_glossary(source_language, target_language)]
        translations: dict[int, str] = {}
        misses: list[SubtitleSegment] = []
        cache_model = getattr(self.provider, "model", None)
        for segment in segments:
            cached = self.database.lookup_translation(source_language, target_language, segment.source_text, cache_model)
            if cached:
                translations[segment.id] = cached
            else:
                misses.append(segment)
        chunks = build_chunks(misses)
        for index, chunk in enumerate(chunks, 1):
            request = TranslationRequest(source_language, target_language,
                [{"id": item.id, "text": item.source_text} for item in chunk.segments], style)
            translations.update(await self._translate_with_recovery(request, report))
            report(f"한국어 번역 중 ({index}/{len(chunks)} 묶음)", 0.1 + 0.6 * index / max(1, len(chunks)))
        report("용어집 적용 및 번역 결과 정리 중", 0.72)
        translated = attach_translations(segments, translations, glossary)
        qa = TranslationQA()
        report("번역 품질 1차 검증 중", 0.78)
        reviewer_ids = set(select_for_review(segments, translated))
        reviewer_ids.update(
            issue.segment_id for issue in qa.validate_issues(segments, translated, glossary) if issue.segment_id is not None
        )
        if review and reviewer_ids:
            candidates = [segment for segment in segments if segment.id in reviewer_ids]
            review_chunks = build_chunks(candidates)
            for index, chunk in enumerate(review_chunks, 1):
                request = TranslationRequest(
                    source_language,
                    target_language,
                    [{"id": item.id, "text": item.source_text} for item in chunk.segments],
                    f"{style}; reviewer: correct meaning, naturalness, protected tokens and glossary compliance",
                )
                translations.update(await self._translate_with_recovery(request, report))
                report(f"번역 품질 재검토 중 ({index}/{len(review_chunks)} 묶음)", 0.8 + 0.1 * index / max(1, len(review_chunks)))
            translated = attach_translations(segments, translations, glossary)
        report("번역 품질 최종 검증 중", 0.92)
        remaining = qa.validate_issues(segments, translated, glossary)
        self.last_qa_issues = [issue.message for issue in remaining]
        report("번역 캐시 저장 중", 0.96)
        for source, translated_segment in zip(segments, translated):
            self.database.remember_translation(
                source_language,
                target_language,
                source.source_text,
                translated_segment.translated_text or "",
                approved=not remaining,
                model=cache_model,
            )
        report("번역 결과 저장 준비 완료", 1.0)
        return translated

    async def _translate_with_recovery(
        self,
        request: TranslationRequest,
        report: Callable[[str, float], None],
    ) -> dict[int, str]:
        """Recover from local models that renumber IDs in a batch response.

        Segment IDs are used to preserve timestamps and must never be guessed for
        a batch.  Retrying each segment separately makes the correspondence
        unambiguous while preserving a real error for malformed single replies.
        """
        try:
            return await self.provider.translate(request)
        except TranslationProviderError as exc:
            if len(request.segments) <= 1 or str(exc) != "provider changed segment IDs or count":
                raise

        total = len(request.segments)
        recovered: dict[int, str] = {}
        for index, segment in enumerate(request.segments, 1):
            report(f"번역 응답 복구 중: 개별 구간 재시도 ({index}/{total})", 0.1)
            single_request = TranslationRequest(
                request.source_language,
                request.target_language,
                [segment],
                request.style,
            )
            recovered.update(await self.provider.translate(single_request))
        return recovered
