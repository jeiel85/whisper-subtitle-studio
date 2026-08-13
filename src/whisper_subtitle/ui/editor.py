from __future__ import annotations

from pathlib import Path

from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.persistence.project import SubtitleProject
from whisper_subtitle.subtitle.editor import (
    EditHistory,
    MergeSegments,
    ReplaceSegment,
    SplitSegment,
)
from whisper_subtitle.subtitle.io import write_subtitles
from whisper_subtitle.subtitle.naming import subtitle_path


def open_project_editor(parent, project_path: Path) -> None:  # type: ignore[no-untyped-def]
    """Open a non-destructive project editor with preview, segment commands and history."""
    from PySide6.QtCore import Qt, QUrl
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget
    from PySide6.QtWidgets import (
        QDialog,
        QHBoxLayout,
        QLabel,
        QMessageBox,
        QPushButton,
        QSlider,
        QTableWidget,
        QTableWidgetItem,
        QVBoxLayout,
    )

    project = SubtitleProject.load(project_path)
    history = EditHistory(project.segments)
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"자막 편집기 — {project.source_media.name}")
    dialog.resize(1180, 760)
    layout = QVBoxLayout(dialog)

    preview_row = QHBoxLayout()
    video = QVideoWidget()
    video.setMinimumHeight(230)
    video.setVisible(project.source_media.is_file())
    preview_row.addWidget(video, 1)
    preview_info = QLabel("선택한 자막을 더블 클릭하면 해당 시점으로 이동합니다.\n원문·번역·타이밍은 표에서 직접 고칠 수 있습니다.")
    preview_info.setWordWrap(True)
    preview_row.addWidget(preview_info)
    layout.addLayout(preview_row)

    player = QMediaPlayer(dialog)
    audio_output = QAudioOutput(dialog)
    player.setAudioOutput(audio_output)
    player.setVideoOutput(video)
    if project.source_media.is_file():
        player.setSource(QUrl.fromLocalFile(str(project.source_media)))
    preview_controls = QHBoxLayout()
    play = QPushButton("재생")
    seek = QSlider()
    seek.setOrientation(Qt.Orientation.Horizontal)
    preview_controls.addWidget(play)
    preview_controls.addWidget(seek, 1)
    layout.addLayout(preview_controls)

    table = QTableWidget(0, 6)
    table.setHorizontalHeaderLabels(["#", "시작 (ms)", "끝 (ms)", "원문", "번역", "검토"])
    table.setColumnWidth(3, 390)
    table.setColumnWidth(4, 390)
    layout.addWidget(table, 1)

    buttons = QHBoxLayout()
    split = QPushButton("선택 분할")
    merge = QPushButton("선택 병합")
    undo = QPushButton("실행 취소")
    redo = QPushButton("다시 실행")
    save = QPushButton("프로젝트와 SRT 저장")
    close = QPushButton("닫기")
    for button in (split, merge, undo, redo):
        buttons.addWidget(button)
    buttons.addStretch()
    buttons.addWidget(save)
    buttons.addWidget(close)
    layout.addLayout(buttons)

    def refresh(select_id: int | None = None) -> None:
        table.setRowCount(len(history.segments))
        for row, segment in enumerate(history.segments):
            review = ", ".join(sorted(segment.flags)) or "—"
            for column, value in enumerate((segment.id, segment.start_ms, segment.end_ms, segment.source_text, segment.translated_text or "", review)):
                item = QTableWidgetItem(str(value))
                if column in {0, 5}:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                table.setItem(row, column, item)
            if segment.id == select_id:
                table.selectRow(row)

    def selected_row() -> int | None:
        rows = table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def apply_pending_edits() -> None:
        def text_at(row: int, column: int) -> str:
            item = table.item(row, column)
            if item is None:
                raise ValueError(f"행 {row + 1}의 값이 비어 있습니다")
            return item.text()

        for row, before in enumerate(list(history.segments)):
            try:
                after = SubtitleSegment(
                    before.id, int(text_at(row, 1)), int(text_at(row, 2)),
                    text_at(row, 3).strip(), before.language,
                    text_at(row, 4).strip() or None, before.confidence,
                    before.no_speech_probability, before.words, before.flags,
                )
            except (AttributeError, ValueError) as exc:
                raise ValueError(f"행 {row + 1}의 자막 내용 또는 타이밍이 유효하지 않습니다") from exc
            if after != before:
                history.execute(ReplaceSegment(before, after))

    def split_segment() -> None:
        row = selected_row()
        if row is None:
            return
        try:
            apply_pending_edits()
            original = history.segments[row]
            text = original.source_text
            pivot = text.rfind(" ")
            if pivot <= 0:
                pivot = len(text) // 2
            left, right = text[:pivot].strip(), text[pivot:].strip()
            history.execute(SplitSegment(original, left, right, (original.start_ms + original.end_ms) // 2))
            refresh(original.id)
        except ValueError as exc:
            QMessageBox.warning(dialog, "분할할 수 없음", str(exc))

    def merge_segments() -> None:
        row = selected_row()
        if row is None or row + 1 >= len(history.segments):
            QMessageBox.information(dialog, "병합", "병합할 첫 번째 자막을 선택하세요.")
            return
        try:
            apply_pending_edits()
            history.execute(MergeSegments(history.segments[row], history.segments[row + 1]))
            refresh(history.segments[row].id)
        except ValueError as exc:
            QMessageBox.warning(dialog, "병합할 수 없음", str(exc))

    def seek_selected() -> None:
        row = selected_row()
        if row is not None:
            player.setPosition(history.segments[row].start_ms)

    def persist() -> None:
        try:
            apply_pending_edits()
        except ValueError as exc:
            QMessageBox.warning(dialog, "저장할 수 없음", str(exc))
            return
        saved = SubtitleProject(project.source_media, project.source_language, history.segments)
        saved.save(project_path)
        write_subtitles(subtitle_path(project.source_media, project.source_language, "srt", project_path.parent), history.segments, "srt")
        if any(segment.translated_text for segment in history.segments):
            write_subtitles(subtitle_path(project.source_media, "ko", "srt", project_path.parent), history.segments, "srt")
        dialog.accept()

    def undo_edit() -> None:
        history.undo()
        refresh()

    def redo_edit() -> None:
        history.redo()
        refresh()

    player.durationChanged.connect(seek.setMaximum)
    player.positionChanged.connect(seek.setValue)
    seek.sliderMoved.connect(player.setPosition)
    play.clicked.connect(lambda: player.pause() if player.playbackState() == QMediaPlayer.PlaybackState.PlayingState else player.play())
    split.clicked.connect(split_segment)
    merge.clicked.connect(merge_segments)
    undo.clicked.connect(undo_edit)
    redo.clicked.connect(redo_edit)
    table.itemDoubleClicked.connect(lambda _: seek_selected())
    save.clicked.connect(persist)
    close.clicked.connect(dialog.reject)
    refresh()
    dialog.exec()
