from __future__ import annotations

import asyncio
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
    from PySide6.QtCore import Qt, QThread, QUrl, Signal
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    from PySide6.QtMultimediaWidgets import QVideoWidget
    from PySide6.QtWidgets import (
        QDialog,
        QFileDialog,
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
    workers: list[QThread] = []

    class SegmentRetranscriptionWorker(QThread):
        completed = Signal(object)
        failed = Signal(str)

        def __init__(self, source: Path, segment: SubtitleSegment) -> None:
            super().__init__(dialog)
            self.source = source
            self.segment = segment

        def run(self) -> None:
            try:
                from whisper_subtitle.application.service import SubtitleApplication
                from whisper_subtitle.config.settings import Settings
                from whisper_subtitle.transcription.engine import TranscriptionOptions

                settings = Settings.load(SubtitleApplication().paths.settings_file)
                transcription = settings.transcription
                options = TranscriptionOptions(
                    str(transcription.get("model", "small")),
                    str(transcription.get("language", "auto")),
                    str(transcription.get("device", "auto")),
                    vad_filter=bool(transcription.get("vad", True)),
                    word_timestamps=bool(transcription.get("word_timestamps", True)),
                )
                self.completed.emit(SubtitleApplication().retranscribe_segment(self.source, self.segment, options))
            except (OSError, RuntimeError, ValueError) as exc:
                self.failed.emit(str(exc))

    class SegmentTranslationWorker(QThread):
        completed = Signal(object)
        failed = Signal(str)

        def __init__(self, segments: list[SubtitleSegment]) -> None:
            super().__init__(dialog)
            self.segments = segments

        def run(self) -> None:
            server = None
            database = None
            try:
                from whisper_subtitle.application.service import SubtitleApplication
                from whisper_subtitle.config.settings import Settings
                from whisper_subtitle.persistence.database import Database
                from whisper_subtitle.runtime.process import LocalLlamaServer
                from whisper_subtitle.translation.providers import (
                    LocalLlamaTranslator,
                    OpenAICompatibleTranslator,
                    TranslationProvider,
                )
                from whisper_subtitle.translation.service import TranslationService

                application = SubtitleApplication()
                settings = Settings.load(application.paths.settings_file)
                provider_name = str(settings.translation.get("provider", "local"))
                provider: TranslationProvider
                if provider_name == "local":
                    model = "qwen3-0.6b-q8"
                    server = LocalLlamaServer(
                        application.prepare_llama_runtime(), application.translation_models.ensure(model),
                        LocalLlamaServer.available_port(),
                    )
                    server.start()
                    provider = LocalLlamaTranslator(server.port, model)
                else:
                    provider = OpenAICompatibleTranslator(
                        str(settings.translation["base_url"]), settings.translation_api_key(),
                        str(settings.translation["model"]),
                    )
                database = Database(application.paths.database_file)
                self.completed.emit(asyncio.run(TranslationService(provider, database).translate(self.segments)))
            except (KeyError, OSError, RuntimeError, ValueError) as exc:
                self.failed.emit(str(exc))
            finally:
                if database is not None:
                    database.close()
                if server is not None:
                    server.stop()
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
    retranscribe = QPushButton("선택 재인식")
    retranslate = QPushButton("선택 재번역")
    approve_memory = QPushButton("번역 메모리 승인")
    previous = QPushButton("이전 자막")
    next_segment = QPushButton("다음 자막")
    undo = QPushButton("실행 취소")
    redo = QPushButton("다시 실행")
    save = QPushButton("프로젝트와 SRT 저장")
    save_as = QPushButton("다른 이름으로 저장")
    close = QPushButton("닫기")
    for button in (previous, next_segment, split, merge, retranscribe, retranslate, approve_memory, undo, redo):
        buttons.addWidget(button)
    buttons.addStretch()
    buttons.addWidget(save)
    buttons.addWidget(save_as)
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

    def retranscribe_segment() -> None:
        row = selected_row()
        if row is None:
            QMessageBox.information(dialog, "선택 재인식", "재인식할 자막을 선택하세요.")
            return
        try:
            apply_pending_edits()
        except ValueError as exc:
            QMessageBox.warning(dialog, "재인식할 수 없음", str(exc))
            return
        worker = SegmentRetranscriptionWorker(project.source_media, history.segments[row])
        workers.append(worker)
        retranscribe.setEnabled(False)
        dialog.setCursor(Qt.CursorShape.WaitCursor)

        def completed(replacement: object) -> None:
            if not isinstance(replacement, SubtitleSegment):
                QMessageBox.warning(dialog, "재인식 실패", "유효하지 않은 재인식 결과입니다.")
                return
            before = next(segment for segment in history.segments if segment.id == replacement.id)
            history.execute(ReplaceSegment(before, replacement))
            refresh(replacement.id)

        def failed(message: str) -> None:
            QMessageBox.warning(dialog, "재인식 실패", message)

        def released() -> None:
            retranscribe.setEnabled(True)
            dialog.unsetCursor()
            if worker in workers:
                workers.remove(worker)

        worker.completed.connect(completed)
        worker.failed.connect(failed)
        worker.finished.connect(released)
        worker.start()

    def selected_segments() -> list[SubtitleSegment]:
        return [history.segments[row.row()] for row in table.selectionModel().selectedRows()]

    def retranslate_segments() -> None:
        segments = selected_segments()
        if not segments:
            QMessageBox.information(dialog, "선택 재번역", "재번역할 자막을 하나 이상 선택하세요.")
            return
        worker = SegmentTranslationWorker(segments)
        workers.append(worker)
        retranslate.setEnabled(False)
        dialog.setCursor(Qt.CursorShape.WaitCursor)

        def completed(translated: object) -> None:
            if not isinstance(translated, list) or not all(isinstance(item, SubtitleSegment) for item in translated):
                QMessageBox.warning(dialog, "재번역 실패", "유효하지 않은 번역 결과입니다.")
                return
            for replacement in translated:
                before = next(segment for segment in history.segments if segment.id == replacement.id)
                history.execute(ReplaceSegment(before, replacement))
            refresh(translated[0].id)

        def failed(message: str) -> None:
            QMessageBox.warning(dialog, "재번역 실패", message)

        def released() -> None:
            retranslate.setEnabled(True)
            dialog.unsetCursor()
            if worker in workers:
                workers.remove(worker)

        worker.completed.connect(completed)
        worker.failed.connect(failed)
        worker.finished.connect(released)
        worker.start()

    def approve_selected_memory() -> None:
        segments = selected_segments()
        approved = [segment for segment in segments if segment.translated_text]
        if not approved:
            QMessageBox.information(dialog, "번역 메모리", "번역문이 있는 자막을 선택하세요.")
            return
        from whisper_subtitle.application.paths import AppPaths
        from whisper_subtitle.persistence.database import Database

        paths = AppPaths.discover()
        paths.ensure()
        database = Database(paths.database_file)
        try:
            for segment in approved:
                database.remember_translation(
                    segment.language, "ko", segment.source_text, segment.translated_text or "", approved=True,
                )
        finally:
            database.close()
        QMessageBox.information(dialog, "번역 메모리", f"{len(approved)}개 번역을 승인된 메모리에 저장했습니다.")

    def seek_selected() -> None:
        row = selected_row()
        if row is not None:
            player.setPosition(history.segments[row].start_ms)

    def select_relative(offset: int) -> None:
        row = selected_row()
        target = 0 if row is None else max(0, min(len(history.segments) - 1, row + offset))
        table.selectRow(target)
        seek_selected()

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

    def persist_as() -> None:
        destination, _ = QFileDialog.getSaveFileName(
            dialog,
            "프로젝트 다른 이름으로 저장",
            str(project_path.with_name(project_path.stem + ".copy.wssproject")),
            "Subtitle Project (*.wssproject *.subtitle-project.json *.json)",
        )
        if not destination:
            return
        try:
            apply_pending_edits()
            SubtitleProject(project.source_media, project.source_language, history.segments).save(Path(destination))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(dialog, "다른 이름으로 저장 실패", str(exc))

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
    retranscribe.clicked.connect(retranscribe_segment)
    retranslate.clicked.connect(retranslate_segments)
    approve_memory.clicked.connect(approve_selected_memory)
    previous.clicked.connect(lambda: select_relative(-1))
    next_segment.clicked.connect(lambda: select_relative(1))
    undo.clicked.connect(undo_edit)
    redo.clicked.connect(redo_edit)
    table.itemDoubleClicked.connect(lambda _: seek_selected())
    save.clicked.connect(persist)
    save_as.clicked.connect(persist_as)
    close.clicked.connect(dialog.reject)
    refresh()
    dialog.exec()
