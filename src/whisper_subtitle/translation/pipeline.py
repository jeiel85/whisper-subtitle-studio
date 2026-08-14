from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

from whisper_subtitle.domain.models import SubtitleSegment


@dataclass(frozen=True)
class GlossaryEntry:
    source_term: str
    target_term: str
    case_sensitive: bool = False


@dataclass(frozen=True)
class TranslationChunk:
    chunk_id: str
    context_before: list[SubtitleSegment]
    segments: list[SubtitleSegment]
    context_after: list[SubtitleSegment]


@dataclass(frozen=True)
class QaIssue:
    segment_id: int | None
    message: str


class TranslationQA:
    def validate_issues(
        self,
        source: list[SubtitleSegment],
        translated: list[SubtitleSegment],
        glossary: Sequence[GlossaryEntry] = (),
    ) -> list[QaIssue]:
        issues: list[QaIssue] = []
        if len(source) != len(translated) or [s.id for s in source] != [s.id for s in translated]:
            issues.append(QaIssue(None, "segment IDs/count changed"))
        for original, result in zip(source, translated):
            if not (result.translated_text or "").strip():
                issues.append(QaIssue(original.id, f"segment {original.id} is empty"))
            protected_tokens = re.findall(
                r"https?://\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|`[^`]+`|\b\d+(?:[.,]\d+)?\b",
                original.source_text,
            )
            for token in protected_tokens:
                if token not in (result.translated_text or ""):
                    issues.append(QaIssue(original.id, f"segment {original.id} lost protected token {token}"))
            source_compact = re.sub(r"\s+", " ", original.source_text).strip().casefold()
            translated_compact = re.sub(r"\s+", " ", result.translated_text or "").strip().casefold()
            if len(source_compact) >= 12 and source_compact == translated_compact:
                issues.append(QaIssue(original.id, f"segment {original.id} appears untranslated"))
            for entry in glossary:
                if _contains(original.source_text, entry.source_term, entry.case_sensitive) and entry.target_term not in (result.translated_text or ""):
                    issues.append(QaIssue(original.id, f"segment {original.id} violates glossary: {entry.source_term}"))
        return issues

    def validate(self, source: list[SubtitleSegment], translated: list[SubtitleSegment], glossary: Sequence[GlossaryEntry] = ()) -> list[str]:
        return [issue.message for issue in self.validate_issues(source, translated, glossary)]

    def score(self, source: list[SubtitleSegment], translated: list[SubtitleSegment], glossary: Sequence[GlossaryEntry] = ()) -> tuple[int, list[str]]:
        errors = self.validate(source, translated, glossary)
        score = max(0, 100 - 20 * len(errors))
        for original, result in zip(source, translated):
            if result.translated_text and len(result.translated_text) / max(1, result.duration_ms / 1000) > 18:
                errors.append(f"segment {original.id} has excessive Korean CPS")
                score = max(0, score - 10)
        return score, errors


def select_for_review(source: list[SubtitleSegment], translated: list[SubtitleSegment], threshold: int = 85) -> list[int]:
    """Returns segment IDs requiring reviewer attention without altering subtitles."""
    candidates: list[int] = []
    for original, result in zip(source, translated):
        low_confidence = original.confidence is not None and original.confidence < -1.0
        needs_review = "needs_review" in original.flags
        excessive_cps = bool(result.translated_text) and len(result.translated_text or "") / max(1, result.duration_ms / 1000) > 18
        if low_confidence or needs_review or excessive_cps:
            candidates.append(original.id)
    return candidates


def _contains(text: str, term: str, case_sensitive: bool) -> bool:
    return term in text if case_sensitive else term.casefold() in text.casefold()


def build_chunks(segments: list[SubtitleSegment], chunk_size: int = 20, context_size: int = 2) -> list[TranslationChunk]:
    return [TranslationChunk(str(index // chunk_size), segments[max(0, index - context_size):index],
                             segments[index:index + chunk_size],
                             segments[index + chunk_size:index + chunk_size + context_size])
            for index in range(0, len(segments), chunk_size)]


def apply_glossary(text: str, entries: Sequence[GlossaryEntry]) -> str:
    for entry in entries:
        flags = 0 if entry.case_sensitive else re.IGNORECASE
        text = re.sub(re.escape(entry.source_term), entry.target_term, text, flags=flags)
    return text


def attach_translations(source: list[SubtitleSegment], translations: dict[int, str], glossary: Sequence[GlossaryEntry] = ()) -> list[SubtitleSegment]:
    return [replace(segment, translated_text=apply_glossary(translations.get(segment.id, ""), glossary)) for segment in source]
