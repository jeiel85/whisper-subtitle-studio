from __future__ import annotations

from pathlib import Path

from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.persistence.project import SubtitleProject
from whisper_subtitle.subtitle.io import write_subtitles


def open_project_editor(parent, project_path: Path) -> None:  # type: ignore[no-untyped-def]
    from PySide6.QtWidgets import (
        QDialog,
        QHBoxLayout,
        QLabel,
        QPushButton,
        QTableWidget,
        QTableWidgetItem,
        QVBoxLayout,
    )

    project = SubtitleProject.load(project_path)
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"자막 편집기 — {project.source_media.name}")
    dialog.resize(1100, 680)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel("원문·번역·타이밍을 직접 수정한 뒤 프로젝트와 SRT로 저장합니다."))
    table = QTableWidget(len(project.segments), 5)
    table.setHorizontalHeaderLabels(["#", "시작 (ms)", "끝 (ms)", "원문", "번역"])
    table.setColumnWidth(3, 380)
    table.setColumnWidth(4, 380)
    for row, segment in enumerate(project.segments):
        for column, value in enumerate((segment.id, segment.start_ms, segment.end_ms, segment.source_text, segment.translated_text or "")):
            table.setItem(row, column, QTableWidgetItem(str(value)))
    layout.addWidget(table)
    buttons = QHBoxLayout()
    save = QPushButton("프로젝트와 SRT 저장")
    close = QPushButton("닫기")
    buttons.addStretch()
    buttons.addWidget(save)
    buttons.addWidget(close)
    layout.addLayout(buttons)

    def persist() -> None:
        def value_at(row: int, column: int) -> str:
            item = table.item(row, column)
            if item is None:
                raise ValueError(f"행 {row + 1}의 값이 비어 있습니다")
            return item.text()

        segments: list[SubtitleSegment] = []
        for row, original in enumerate(project.segments):
            try:
                start = int(value_at(row, 1))
                end = int(value_at(row, 2))
            except (AttributeError, ValueError) as exc:
                raise ValueError(f"행 {row + 1}의 타이밍이 유효하지 않습니다") from exc
            source = value_at(row, 3).strip()
            translated = value_at(row, 4).strip() or None
            segments.append(SubtitleSegment(row + 1, start, end, source, original.language, translated, original.confidence, original.no_speech_probability, original.words, original.flags))
        saved = SubtitleProject(project.source_media, project.source_language, segments)
        saved.save(project_path)
        write_subtitles(project_path.with_suffix(".srt"), segments, "srt")
        if any(segment.translated_text for segment in segments):
            write_subtitles(project_path.with_name(f"{project_path.stem}.kr.srt"), segments, "srt")
        dialog.accept()

    save.clicked.connect(persist)
    close.clicked.connect(dialog.reject)
    dialog.exec()
