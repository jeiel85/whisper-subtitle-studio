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


class TranslationQA:
    def validate(self, source: list[SubtitleSegment], translated: list[SubtitleSegment], glossary: Sequence[GlossaryEntry] = ()) -> list[str]:
        errors: list[str] = []
        if len(source) != len(translated) or [s.id for s in source] != [s.id for s in translated]:
            errors.append("segment IDs/count changed")
        for original, result in zip(source, translated):
            if not (result.translated_text or "").strip():
                errors.append(f"segment {original.id} is empty")
            for token in re.findall(r"https?://\S+|\b\d+(?:[.,]\d+)?\b", original.source_text):
                if token not in (result.translated_text or ""):
                    errors.append(f"segment {original.id} lost protected token {token}")
            for entry in glossary:
                if _contains(original.source_text, entry.source_term, entry.case_sensitive) and entry.target_term not in (result.translated_text or ""):
                    errors.append(f"segment {original.id} violates glossary: {entry.source_term}")
        return errors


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
