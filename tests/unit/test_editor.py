from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.subtitle.editor import (
    EditHistory,
    MergeSegments,
    ReplaceSegment,
    SplitSegment,
)


def segment(identifier: int, start: int, end: int, text: str) -> SubtitleSegment:
    return SubtitleSegment(identifier, start, end, text, "en")


def test_replace_undo_redo() -> None:
    original = segment(1, 0, 1000, "before")
    history = EditHistory([original])
    history.execute(ReplaceSegment(original, segment(1, 0, 1000, "after")))
    assert history.segments[0].source_text == "after"
    history.undo()
    assert history.segments[0].source_text == "before"
    history.redo()
    assert history.segments[0].source_text == "after"


def test_split_and_merge() -> None:
    original = segment(1, 0, 2000, "one two")
    history = EditHistory([original])
    history.execute(SplitSegment(original, "one", "two", 1000))
    assert [item.source_text for item in history.segments] == ["one", "two"]
    history = EditHistory([segment(1, 0, 900, "one"), segment(2, 1000, 2000, "two")])
    history.execute(MergeSegments(*history.segments))
    assert history.segments[0].source_text == "one two"
