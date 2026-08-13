from __future__ import annotations

from dataclasses import replace

from whisper_subtitle.domain.models import SubtitleSegment


class EditHistory:
    def __init__(self, segments: list[SubtitleSegment]) -> None:
        self.segments = list(segments)
        self._undo: list[EditCommand] = []
        self._redo: list[EditCommand] = []

    def execute(self, command: EditCommand) -> None:
        self.segments = command.apply(self.segments)
        self._undo.append(command)
        self._redo.clear()

    def undo(self) -> None:
        if not self._undo:
            return
        command = self._undo.pop()
        self.segments = command.revert(self.segments)
        self._redo.append(command)

    def redo(self) -> None:
        if not self._redo:
            return
        command = self._redo.pop()
        self.segments = command.apply(self.segments)
        self._undo.append(command)


class EditCommand:
    def apply(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        raise NotImplementedError

    def revert(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        raise NotImplementedError


class ReplaceSegment(EditCommand):
    def __init__(self, before: SubtitleSegment, after: SubtitleSegment) -> None:
        self.before, self.after = before, after

    def apply(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        return [self.after if segment.id == self.before.id else segment for segment in segments]

    def revert(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        return [self.before if segment.id == self.after.id else segment for segment in segments]


class SplitSegment(EditCommand):
    def __init__(self, original: SubtitleSegment, left_text: str, right_text: str, split_ms: int) -> None:
        if not original.start_ms < split_ms < original.end_ms or not left_text.strip() or not right_text.strip():
            raise ValueError("invalid subtitle split")
        self.original = original
        self.left = replace(original, source_text=left_text.strip(), end_ms=split_ms)
        self.right = replace(original, id=original.id + 1, source_text=right_text.strip(), start_ms=split_ms)

    def apply(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        result: list[SubtitleSegment] = []
        for segment in segments:
            if segment.id == self.original.id:
                result.extend((self.left, self.right))
            else:
                result.append(segment)
        return _renumber(result)

    def revert(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        index = next(index for index, segment in enumerate(segments) if segment.id == self.left.id)
        return _renumber(segments[:index] + [self.original] + segments[index + 2:])


class MergeSegments(EditCommand):
    def __init__(self, first: SubtitleSegment, second: SubtitleSegment) -> None:
        if second.start_ms < first.end_ms:
            raise ValueError("overlapping segments cannot be merged")
        self.first, self.second = first, second
        self.merged = replace(first, end_ms=second.end_ms, source_text=f"{first.source_text} {second.source_text}".strip())

    def apply(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        index = next(index for index, segment in enumerate(segments) if segment.id == self.first.id)
        if index + 1 >= len(segments) or segments[index + 1].id != self.second.id:
            raise ValueError("segments are no longer adjacent")
        return _renumber(segments[:index] + [self.merged] + segments[index + 2:])

    def revert(self, segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
        index = next(index for index, segment in enumerate(segments) if segment.id == self.merged.id)
        return _renumber(segments[:index] + [self.first, self.second] + segments[index + 1:])


def _renumber(segments: list[SubtitleSegment]) -> list[SubtitleSegment]:
    return [replace(segment, id=index) for index, segment in enumerate(segments, 1)]
