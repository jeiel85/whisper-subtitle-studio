from __future__ import annotations

import asyncio
import importlib.util
import sys
from pathlib import Path
from threading import Event
from time import monotonic

from whisper_subtitle.application.service import SubtitleApplication
from whisper_subtitle.media.scanner import AUDIO_EXTENSIONS, VIDEO_EXTENSIONS, MediaScanner
from whisper_subtitle.transcription.engine import (
    TranscriptionCancelled,
    TranscriptionError,
    TranscriptionOptions,
)


def run_gui() -> int:
    try:
        from PySide6.QtCore import Qt, QThread, QTimer, Signal
        from PySide6.QtGui import QFont, QIcon
        from PySide6.QtWidgets import (
            QAbstractItemView,
            QApplication,
            QCheckBox,
            QComboBox,
            QDialog,
            QDialogButtonBox,
            QFileDialog,
            QFormLayout,
            QFrame,
            QGridLayout,
            QHBoxLayout,
            QInputDialog,
            QLabel,
            QLineEdit,
            QMainWindow,
            QMessageBox,
            QProgressBar,
            QPushButton,
            QSplitter,
            QStatusBar,
            QTreeWidget,
            QTreeWidgetItem,
            QVBoxLayout,
            QWidget,
        )
    except ImportError as exc:
        raise RuntimeError("PySide6 is not installed; install the [gui] extra") from exc

    class TranscriptionWorker(QThread):
        completed = Signal(str, str)
        failed = Signal(str, str)
        cancelled = Signal(str)
        progress = Signal(str, int, str)
        stage = Signal(str, str)

        def __init__(self, source: Path, output_dir: Path, options: TranscriptionOptions, formats: list[str]) -> None:
            super().__init__()
            self.source, self.output_dir, self.options, self.formats = source, output_dir, options, formats
            self.collision_policy = "skip"
            self.translation_config: tuple[str, str, str, str] | None = None
            self.cancel_event, self.pause_event = Event(), Event()

        def request_cancel(self) -> None:
            self.cancel_event.set()

        def toggle_pause(self) -> bool:
            if self.pause_event.is_set():
                self.pause_event.clear()
                return False
            self.pause_event.set()
            return True

        def _report_progress(self, progress: float) -> None:
            self.progress.emit(str(self.source), round(progress * 100), "음성 인식 및 자막 구간 분석 중")

        def _report_translation_progress(self, stage: str, progress: float) -> None:
            self.progress.emit(str(self.source), round(progress * 100), stage)

        def run(self) -> None:
            try:
                from dataclasses import replace

                self.stage.emit(str(self.source), "작업 환경을 초기화하는 중")
                application = SubtitleApplication()
                try:
                    application.prepare_media_runtime()
                    duration_ms = application.probe.probe(self.source).duration_ms
                except RuntimeError:
                    duration_ms = None
                options = replace(
                    self.options, cancel_event=self.cancel_event, pause_event=self.pause_event,
                    progress_callback=self._report_progress, duration_ms=duration_ms,
                )
                outputs = application.transcribe(
                    self.source, self.output_dir, options, tuple(self.formats), self.collision_policy,
                    stage_callback=lambda detail: self.stage.emit(str(self.source), detail),
                )
                if self.translation_config is not None:
                    from whisper_subtitle.runtime.process import LocalLlamaServer
                    from whisper_subtitle.translation.providers import (
                        LocalLlamaTranslator,
                        OpenAICompatibleTranslator,
                    )

                    provider_kind, base_url, api_key, model = self.translation_config
                    from whisper_subtitle.persistence.project import project_path

                    current_project = project_path(self.source, self.output_dir)
                    if provider_kind == "local":
                        self.stage.emit(str(self.source), "로컬 번역 엔진과 모델 준비 중")
                        server = LocalLlamaServer(
                            application.prepare_llama_runtime(), application.translation_models.ensure(model),
                            LocalLlamaServer.available_port(),
                        )
                        try:
                            server.start()
                            self.stage.emit(str(self.source), "로컬 번역 서버 연결 확인 중")
                            asyncio.run(application.translate_project(
                                current_project, LocalLlamaTranslator(server.port, model),
                                stage_callback=lambda detail: self.stage.emit(str(self.source), detail),
                                progress_callback=self._report_translation_progress,
                            ))
                        finally:
                            server.stop()
                    else:
                        asyncio.run(application.translate_project(
                            current_project, OpenAICompatibleTranslator(base_url, api_key, model),
                            stage_callback=lambda detail: self.stage.emit(str(self.source), detail),
                            progress_callback=self._report_translation_progress,
                        ))
                if outputs:
                    language = outputs[0].stem.split(".")[-1]
                else:
                    try:
                        from whisper_subtitle.persistence.project import (
                            SubtitleProject,
                            project_path,
                        )
                        existing = SubtitleProject.load(project_path(self.source, self.output_dir))
                        language = f"인식 생략 ({existing.source_language})"
                    except (OSError, ValueError, KeyError, TypeError):
                        language = "인식 생략"
                self.completed.emit(str(self.source), language)
            except TranscriptionCancelled:
                self.cancelled.emit(str(self.source))
            except (OSError, RuntimeError, TranscriptionError, ValueError) as exc:
                self.failed.emit(str(self.source), str(exc))
            except Exception as exc:  # noqa: BLE001 - surface unexpected failures instead of hanging the queue row
                self.failed.emit(str(self.source), f"예기치 못한 오류: {type(exc).__name__}: {exc}")

    class FolderScanWorker(QThread):
        completed = Signal(object, str)
        failed = Signal(str)

        def __init__(self, folder: Path) -> None:
            super().__init__()
            self.folder = folder

        def run(self) -> None:
            try:
                paths = MediaScanner().scan(self.folder, recursive=True)
                self.completed.emit(paths, str(self.folder))
            except OSError as exc:
                self.failed.emit(str(exc))
            except Exception as exc:  # noqa: BLE001 - surface unexpected failures instead of hanging the folder scan
                self.failed.emit(f"예기치 못한 오류: {type(exc).__name__}: {exc}")

    class PreparationWorker(QThread):
        completed = Signal(str)
        failed = Signal(str)
        progress = Signal(str, int)

        def __init__(self, paths, target: str, model_id: str = "base") -> None:  # type: ignore[no-untyped-def]
            super().__init__()
            self.paths, self.target, self.model_id = paths, target, model_id

        def run(self) -> None:
            try:
                application = SubtitleApplication(self.paths)
                report = lambda label, value: self.progress.emit(label, round(value * 100))
                if self.target == "startup":
                    application.prepare_transcription_assets(self.model_id, report)
                elif self.target == "whisper":
                    application.models.ensure(self.model_id, lambda value: report(f"Whisper {self.model_id} 다운로드", value))
                elif self.target == "ffmpeg":
                    application.prepare_media_runtime(lambda value: report("FFmpeg 다운로드", value))
                elif self.target == "translation":
                    application.prepare_llama_runtime(lambda value: report("llama.cpp 다운로드", value))
                    application.translation_models.ensure("qwen3-1.7b-q8", lambda value: report("번역 모델 다운로드", value))
                else:
                    raise ValueError(f"unknown preparation target: {self.target}")
                self.completed.emit(self.target)
            except (OSError, RuntimeError, ValueError) as exc:
                self.failed.emit(str(exc))
            except Exception as exc:  # noqa: BLE001 - surface unexpected failures instead of hanging the preparation worker
                self.failed.emit(f"예기치 못한 오류: {type(exc).__name__}: {exc}")

    class SubtitleWindow(QMainWindow):
        media_extensions = MediaScanner()

        def __init__(self) -> None:
            super().__init__()
            self._workers: list[QThread] = []
            self._workers_by_item: dict[int, TranscriptionWorker] = {}
            self._activity_started: dict[int, float] = {}
            self._progress_by_item: dict[int, int] = {}
            self._activity_tick = 0
            self._initial_preparation_pending = False
            from whisper_subtitle.application.paths import AppPaths
            from whisper_subtitle.config.settings import Settings
            self._paths = AppPaths.discover()
            self._paths.ensure()
            from whisper_subtitle.jobs.queue import Job, JobQueue
            from whisper_subtitle.persistence.database import Database

            self._database = Database(self._paths.database_file)
            self._jobs = JobQueue(self._database)
            self._job_by_item: dict[int, Job] = {}
            self._settings = Settings.load(self._paths.settings_file)
            self.setAcceptDrops(True)
            self.setWindowTitle("Whisper Subtitle Studio")
            self.setMinimumSize(1080, 700)
            self.resize(1240, 790)
            self._build_ui()
            self.model.currentIndexChanged.connect(self._persist_selected_model)
            self._activity_timer = QTimer(self)
            self._activity_timer.setInterval(500)
            self._activity_timer.timeout.connect(self._refresh_activity_indicators)
            self._activity_timer.start()
            self._restore_settings()
            self._restore_jobs()
            self._refresh_runtime_status()
            self._start_initial_preparation()

        def _start_initial_preparation(self) -> None:
            if bool(self._settings.startup.get("transcription_assets_ready", False)):
                return
            model_id = ["small", "base", "medium", "large-v3"][self.model.currentIndex()]
            worker = PreparationWorker(self._paths, "startup", model_id)
            self._initial_preparation_pending = True
            self._workers.append(worker)
            self.runtime_badge.setText("● 첫 실행 준비 중")
            self.start.setEnabled(False)
            self.statusBar().showMessage(f"첫 실행 준비 중: FFmpeg 및 Whisper {model_id} 모델을 다운로드합니다.")

            def completed(_target: str) -> None:
                self._initial_preparation_pending = False
                self._settings.startup["transcription_assets_ready"] = True
                self._settings.save(self._paths.settings_file)
                self._refresh_runtime_status()
                self.statusBar().showMessage(f"첫 실행 준비 완료: Whisper {model_id} 모델을 사용할 수 있습니다.")

            def failed(message: str) -> None:
                self._initial_preparation_pending = False
                self.runtime_badge.setText("● 첫 실행 준비 실패")
                self.statusBar().showMessage("첫 실행 준비에 실패했습니다. 모델 관리에서 다시 준비할 수 있습니다.")
                QMessageBox.warning(self, "첫 실행 준비 실패", f"FFmpeg 또는 Whisper 모델을 준비하지 못했습니다.\n\n{message}")

            def released() -> None:
                if worker in self._workers:
                    self._workers.remove(worker)

            def progress(label: str, percent: int) -> None:
                self.statusBar().showMessage(f"첫 실행 준비 중: {label} ({percent}%)")

            worker.completed.connect(completed)
            worker.failed.connect(failed)
            worker.progress.connect(progress)
            worker.finished.connect(released)
            worker.start()

        def _build_ui(self) -> None:
            root = QWidget()
            root.setObjectName("root")
            layout = QVBoxLayout(root)
            layout.setContentsMargins(26, 22, 26, 18)
            layout.setSpacing(16)

            header = QHBoxLayout()
            title_box = QVBoxLayout()
            eyebrow = QLabel("LOCAL-FIRST SUBTITLE WORKBENCH")
            eyebrow.setObjectName("eyebrow")
            title = QLabel("Whisper Subtitle Studio")
            title.setObjectName("title")
            subtitle = QLabel("미디어를 추가하면 원문 자막을 만들고, 준비된 환경에서 한국어 번역 작업으로 이어집니다.")
            subtitle.setObjectName("subtitle")
            title_box.addWidget(eyebrow)
            title_box.addWidget(title)
            title_box.addWidget(subtitle)
            header.addLayout(title_box)
            header.addStretch()
            self.runtime_badge = QLabel()
            self.runtime_badge.setObjectName("runtimeBadge")
            header.addWidget(self.runtime_badge, alignment=Qt.AlignmentFlag.AlignTop)
            layout.addLayout(header)

            splitter = QSplitter(Qt.Orientation.Horizontal)
            splitter.setChildrenCollapsible(False)
            splitter.addWidget(self._build_queue_panel())
            splitter.addWidget(self._build_settings_panel())
            splitter.setSizes([800, 360])
            layout.addWidget(splitter, 1)

            self.setCentralWidget(root)
            bar = QStatusBar()
            bar.showMessage("파일 또는 폴더를 추가해 작업을 시작하세요.")
            self.setStatusBar(bar)
            self.setStyleSheet("""
                QWidget#root { background: #10161f; color: #e8eef7; font-family: "Segoe UI"; }
                QLabel#eyebrow { color: #6dd6c5; font-size: 10px; font-weight: 700; letter-spacing: 1.4px; }
                QLabel#title { color: #f5f8fc; font-size: 28px; font-weight: 700; }
                QLabel#subtitle { color: #91a2b8; font-size: 12px; }
                QLabel#runtimeBadge { background: #1a3135; color: #91e2d6; border: 1px solid #28545a; border-radius: 10px; padding: 7px 11px; font-size: 11px; font-weight: 600; }
                QFrame#panel { background: #17202c; border: 1px solid #29394b; border-radius: 12px; }
                QLabel#panelTitle { color: #f1f5fa; font-size: 15px; font-weight: 700; }
                QLabel#hint { color: #8fa0b5; font-size: 11px; }
                QLabel#drop { color: #9fb1c7; font-size: 14px; font-weight: 600; border: 1px dashed #43637a; border-radius: 9px; padding: 26px; background: #142330; }
                QTreeWidget { background: #111923; border: 1px solid #29394b; border-radius: 8px; alternate-background-color: #15202b; color: #dfe8f3; }
                QTreeWidget::item { height: 31px; padding-left: 6px; }
                QTreeWidget::item:selected { background: #1e5870; }
                QPushButton { background: #263a4f; border: 1px solid #3a5871; border-radius: 7px; padding: 8px 12px; color: #edf4fc; font-weight: 600; }
                QPushButton:hover { background: #314b64; }
                QPushButton#primary { background: #2ca58d; border: 1px solid #53c8b2; color: #071715; }
                QPushButton#primary:hover { background: #48bca6; }
                QPushButton:disabled { background: #25313d; border-color: #2f3d49; color: #718095; }
                QComboBox { background: #111923; border: 1px solid #31475d; border-radius: 6px; padding: 7px 9px; color: #e8eef7; }
                QCheckBox { color: #c9d5e3; padding: 3px; }
                QProgressBar { background: #0e1721; border: 1px solid #38516a; border-radius: 6px; min-height: 14px; color: #dcecf7; text-align: center; }
                QProgressBar::chunk { background: #2ca58d; border-radius: 5px; }
                QStatusBar { background: #0d131b; color: #94a6ba; }
            """)

        def _panel(self) -> tuple[QFrame, QVBoxLayout]:
            panel = QFrame()
            panel.setObjectName("panel")
            panel_layout = QVBoxLayout(panel)
            panel_layout.setContentsMargins(18, 18, 18, 18)
            panel_layout.setSpacing(12)
            return panel, panel_layout

        def _build_queue_panel(self) -> QWidget:
            panel, layout = self._panel()
            top = QHBoxLayout()
            labels = QVBoxLayout()
            heading = QLabel("작업 대기열")
            heading.setObjectName("panelTitle")
            labels.addWidget(heading)
            note = QLabel("지원되는 영상·오디오 파일만 대기열에 추가됩니다.")
            note.setObjectName("hint")
            labels.addWidget(note)
            top.addLayout(labels)
            top.addStretch()
            add_file = QPushButton("파일 추가")
            add_file.clicked.connect(self._choose_files)
            add_folder = QPushButton("폴더 추가")
            add_folder.clicked.connect(self._choose_folder)
            open_project = QPushButton("자막 프로젝트 열기")
            open_project.clicked.connect(self._open_project)
            manage_models = QPushButton("모델 관리")
            manage_models.clicked.connect(self._open_model_manager)
            glossary = QPushButton("용어집")
            glossary.clicked.connect(self._open_glossary)
            top.addWidget(add_file)
            top.addWidget(add_folder)
            top.addWidget(open_project)
            top.addWidget(manage_models)
            top.addWidget(glossary)
            layout.addLayout(top)

            self.drop_label = QLabel("여기에 미디어 파일을 끌어놓으세요")
            self.drop_label.setObjectName("drop")
            self.drop_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.drop_label)
            self.queue = QTreeWidget()
            self.queue.setHeaderLabels(["파일", "길이", "상태", "진행률"])
            self.queue.setAlternatingRowColors(True)
            self.queue.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            self.queue.setColumnWidth(0, 420)
            self.queue.setColumnWidth(1, 100)
            self.queue.setColumnWidth(2, 160)
            self.queue.setColumnWidth(3, 170)
            layout.addWidget(self.queue, 1)
            actions = QGridLayout()
            actions.setSpacing(8)
            remove = QPushButton("선택 제거")
            remove.clicked.connect(self._remove_selected)
            clear_all = QPushButton("전체 삭제")
            clear_all.clicked.connect(self._clear_queue)
            select_audio = QPushButton("오디오 트랙 선택")
            select_audio.clicked.connect(self._select_audio_for_selected)
            up = QPushButton("순서 위로")
            up.clicked.connect(lambda: self._move_selected(-1))
            down = QPushButton("순서 아래로")
            down.clicked.connect(lambda: self._move_selected(1))
            self.pause = QPushButton("일시정지 / 재개")
            self.pause.clicked.connect(self._toggle_selected_pause)
            self.cancel = QPushButton("선택 취소")
            self.cancel.clicked.connect(self._cancel_selected)
            stop_all = QPushButton("전체 중지")
            stop_all.clicked.connect(self._stop_all)
            self.retry = QPushButton("실패 작업 재시도")
            self.retry.clicked.connect(self._retry_selected)
            self.start = QPushButton("자막 생성 시작")
            self.start.setObjectName("primary")
            self.start.clicked.connect(self._start_jobs)
            queue_actions = (remove, clear_all, select_audio, up, down)
            execution_actions = (self.pause, self.cancel, stop_all, self.retry)
            for button in (*queue_actions, *execution_actions, self.start):
                button.setMinimumWidth(button.sizeHint().width())
            for column, button in enumerate(queue_actions):
                actions.addWidget(button, 0, column)
            for column, button in enumerate(execution_actions):
                actions.addWidget(button, 1, column)
            actions.setColumnStretch(5, 1)
            actions.addWidget(self.start, 1, 6)
            layout.addLayout(actions)
            return panel

        def _build_settings_panel(self) -> QWidget:
            panel, layout = self._panel()
            heading = QLabel("자막 설정")
            heading.setObjectName("panelTitle")
            layout.addWidget(heading)
            hint = QLabel("처리 설정은 대기열을 시작할 때 적용됩니다.")
            hint.setObjectName("hint")
            layout.addWidget(hint)
            grid = QGridLayout()
            grid.setVerticalSpacing(10)
            self.model = self._combo(["균형 — small", "빠름 — base", "고품질 — medium", "최고품질 — large-v3"], 1)
            self.language = self._combo(["언어 자동 감지", "한국어", "영어", "일본어", "중국어"], 0)
            self.device = self._combo(["자동", "CPU", "NVIDIA GPU"], 0)
            self.output = self._combo(["원본 파일 폴더", "사용자 지정 폴더"], 0)
            self.collision = self._combo(["기존 결과 유지 — 건너뛰기", "새 이름으로 보관", "기존 파일 덮어쓰기"], 0)
            self.output.currentIndexChanged.connect(self._choose_output_directory)
            self._custom_output_directory: Path | None = None
            for row, (name, control) in enumerate((("Whisper 모델", self.model), ("음성 언어", self.language), ("처리 장치", self.device), ("출력 위치", self.output), ("기존 결과 처리", self.collision))):
                label = QLabel(name)
                label.setObjectName("hint")
                grid.addWidget(label, row, 0)
                grid.addWidget(control, row, 1)
            layout.addLayout(grid)
            formats = QLabel("내보내기 형식")
            formats.setObjectName("hint")
            layout.addWidget(formats)
            self.srt = QCheckBox("SRT 자막")
            self.srt.setChecked(True)
            self.vtt = QCheckBox("WebVTT 자막")
            self.txt = QCheckBox("TXT 대본")
            self.json = QCheckBox("JSON 프로젝트 데이터")
            for format_checkbox in (self.srt, self.vtt, self.txt, self.json):
                layout.addWidget(format_checkbox)
            layout.addSpacing(6)
            self.translation = QCheckBox("한국어 번역 생성 (.kr.srt)")
            layout.addWidget(self.translation)
            self.translation_provider = self._combo(["로컬 Qwen (자동 준비)", "원격 OpenAI 호환"], 0)
            self.translation_provider.currentIndexChanged.connect(self._update_translation_state)
            layout.addWidget(self.translation_provider)
            configure_translation = QPushButton("번역 Provider 설정")
            configure_translation.clicked.connect(self._configure_translation)
            layout.addWidget(configure_translation)
            runtime_note = QLabel("로컬 모델은 PC에서만 처리합니다. 원격 API 키는 Windows DPAPI로 암호화해 저장됩니다.")
            runtime_note.setObjectName("hint")
            runtime_note.setWordWrap(True)
            layout.addWidget(runtime_note)
            layout.addStretch()
            diagnostic = QPushButton("시스템 진단 다시 확인")
            diagnostic.clicked.connect(self._refresh_runtime_status)
            layout.addWidget(diagnostic)
            export_diagnostic = QPushButton("진단 ZIP 내보내기")
            export_diagnostic.clicked.connect(self._export_diagnostics)
            layout.addWidget(export_diagnostic)
            check_updates = QPushButton("업데이트 확인")
            check_updates.clicked.connect(self._check_for_updates)
            layout.addWidget(check_updates)
            return panel

        def _restore_settings(self) -> None:
            model_names = ["small", "base", "medium", "large-v3"]
            language_names = ["auto", "ko", "en", "ja", "zh"]
            device_names = ["auto", "cpu", "cuda"]
            transcription = self._settings.transcription
            for control, values, key in ((self.model, model_names, "model"), (self.language, language_names, "language"), (self.device, device_names, "device")):
                value = str(transcription.get(key, values[0]))
                if value in values:
                    control.setCurrentIndex(values.index(value))
            configured_formats = self._settings.subtitle.get("formats", ["srt"])
            formats = set(configured_formats) if isinstance(configured_formats, list) else {"srt"}
            self.srt.setChecked("srt" in formats)
            self.vtt.setChecked("vtt" in formats)
            self.txt.setChecked("txt" in formats)
            self.json.setChecked("json" in formats)
            collision_values = ["skip", "rename", "overwrite"]
            collision = str(self._settings.subtitle.get("overwrite_policy", "skip"))
            if collision in collision_values:
                self.collision.setCurrentIndex(collision_values.index(collision))
            self.translation.setChecked(bool(self._settings.translation.get("enabled", False)))
            provider = str(self._settings.translation.get("provider", "local"))
            self.translation_provider.setCurrentIndex(0 if provider == "local" else 1)
            self._update_translation_state()

        def _save_settings(self) -> None:
            self._settings.transcription.update({"model": ["small", "base", "medium", "large-v3"][self.model.currentIndex()], "language": ["auto", "ko", "en", "ja", "zh"][self.language.currentIndex()], "device": ["auto", "cpu", "cuda"][self.device.currentIndex()]})
            self._settings.subtitle["formats"] = [name for enabled, name in ((self.srt.isChecked(), "srt"), (self.vtt.isChecked(), "vtt"), (self.txt.isChecked(), "txt"), (self.json.isChecked(), "json")) if enabled]
            self._settings.subtitle["overwrite_policy"] = ["skip", "rename", "overwrite"][self.collision.currentIndex()]
            self._settings.translation["enabled"] = self.translation.isChecked()
            self._settings.translation["provider"] = "local" if self.translation_provider.currentIndex() == 0 else "openai_compatible"
            self._settings.save(self._paths.settings_file)

        def _persist_selected_model(self, _index: int) -> None:
            self._settings.transcription["model"] = ["small", "base", "medium", "large-v3"][self.model.currentIndex()]
            self._settings.save(self._paths.settings_file)

        def _translation_ready(self) -> bool:
            if self.translation_provider.currentIndex() == 0:
                return True
            return bool(
                str(self._settings.translation.get("base_url", "")).strip()
                and str(self._settings.translation.get("model", "")).strip()
                and str(self._settings.translation.get("api_key_protected", "")).strip()
            )

        def _update_translation_state(self) -> None:
            ready = self._translation_ready()
            self.translation.setEnabled(ready)
            self.translation.setToolTip("" if ready else "번역 Provider 설정에서 URL, 모델, API 키를 입력하세요.")
            if not ready:
                self.translation.setChecked(False)

        def _configure_translation(self) -> None:
            dialog = QDialog(self)
            dialog.setWindowTitle("OpenAI 호환 번역 Provider")
            form = QFormLayout(dialog)
            base_url = QLineEdit(str(self._settings.translation.get("base_url", "")))
            base_url.setPlaceholderText("https://api.example.com/v1")
            model = QLineEdit(str(self._settings.translation.get("model", "")))
            model.setPlaceholderText("번역 모델 ID")
            api_key = QLineEdit()
            api_key.setEchoMode(QLineEdit.EchoMode.Password)
            api_key.setPlaceholderText("새 API 키 입력 시에만 변경")
            form.addRow("Base URL", base_url)
            form.addRow("모델", model)
            form.addRow("API 키", api_key)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
            buttons.accepted.connect(dialog.accept)
            buttons.rejected.connect(dialog.reject)
            form.addRow(buttons)
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            self._settings.translation["base_url"] = base_url.text().strip().rstrip("/")
            self._settings.translation["model"] = model.text().strip()
            if api_key.text():
                try:
                    self._settings.set_translation_api_key(api_key.text())
                except RuntimeError as exc:
                    QMessageBox.warning(self, "API 키 저장 실패", str(exc))
                    return
            self._settings.save(self._paths.settings_file)
            self._update_translation_state()

        @staticmethod
        def _combo(items: list[str], current: int) -> QComboBox:
            control = QComboBox()
            control.addItems(items)
            control.setCurrentIndex(current)
            return control

        def _refresh_runtime_status(self) -> None:
            if self._initial_preparation_pending:
                self.runtime_badge.setText("● 첫 실행 준비 중")
                self.start.setEnabled(False)
                return
            available = importlib.util.find_spec("faster_whisper") is not None
            if available:
                self.runtime_badge.setText("● Whisper 런타임 준비됨")
                self.start.setEnabled(self.queue.topLevelItemCount() > 0)
                self.statusBar().showMessage("Whisper 런타임이 준비되었습니다.")
            else:
                self.runtime_badge.setText("● Whisper 런타임 설치 필요")
                self.start.setEnabled(False)
                self.statusBar().showMessage("자막 생성을 위해 faster-whisper 런타임 설치가 필요합니다.")

        def _choose_files(self) -> None:
            names, _ = QFileDialog.getOpenFileNames(self, "미디어 파일 추가", "", "미디어 파일 (*.mp4 *.avi *.mkv *.mov *.wmv *.m4v *.webm *.ts *.mts *.m2ts *.mp3 *.wav *.m4a *.aac *.flac *.ogg *.opus)")
            self._add_paths([Path(name) for name in names])

        def _choose_folder(self) -> None:
            name = QFileDialog.getExistingDirectory(self, "미디어 폴더 추가")
            if name:
                folder = Path(name)
                worker = FolderScanWorker(folder)
                self._workers.append(worker)  # Keep the scan worker alive until its signal arrives.
                self.statusBar().showMessage(f"폴더를 검색 중입니다: {folder}")

                def completed(paths: object, scanned_folder: str) -> None:
                    if not isinstance(paths, list) or not all(isinstance(path, Path) for path in paths):
                        QMessageBox.warning(self, "폴더 추가 실패", "폴더 검색 결과가 올바르지 않습니다.")
                        return
                    self._add_paths(paths)
                    if paths:
                        self.statusBar().showMessage(f"{len(paths)}개 미디어 파일을 대기열에 추가했습니다: {scanned_folder}")
                    else:
                        QMessageBox.information(self, "미디어 파일 없음", "선택한 폴더와 하위 폴더에서 지원되는 미디어 파일을 찾지 못했습니다.")

                def failed(message: str) -> None:
                    QMessageBox.warning(self, "폴더 검색 실패", message)

                def released() -> None:
                    if worker in self._workers:
                        self._workers.remove(worker)

                worker.completed.connect(completed)
                worker.failed.connect(failed)
                worker.finished.connect(released)
                worker.start()

        def _choose_output_directory(self, index: int) -> None:
            if index != 1:
                return
            selected = QFileDialog.getExistingDirectory(self, "자막 출력 폴더 선택")
            if not selected:
                self.output.blockSignals(True)
                self.output.setCurrentIndex(0)
                self.output.blockSignals(False)
                return
            self._custom_output_directory = Path(selected)
            self.statusBar().showMessage(f"출력 폴더: {selected}")

        def _open_project(self) -> None:
            path, _ = QFileDialog.getOpenFileName(self, "자막 프로젝트 열기", "", "Subtitle Project (*.wssproject *.subtitle-project.json *.json)")
            if not path:
                return
            try:
                from whisper_subtitle.ui.editor import open_project_editor
                open_project_editor(self, Path(path))
            except (OSError, ValueError, KeyError) as exc:
                QMessageBox.warning(self, "자막 프로젝트 열기 실패", str(exc))

        def _open_model_manager(self) -> None:
            application = SubtitleApplication(self._paths)
            dialog = QDialog(self)
            dialog.setWindowTitle("모델 및 런타임 관리")
            dialog.resize(610, 360)
            layout = QVBoxLayout(dialog)
            layout.addWidget(QLabel("모든 모델과 런타임은 이 PC에만 저장됩니다. 준비 작업은 다운로드 크기에 따라 시간이 걸릴 수 있습니다."))
            form = QFormLayout()
            whisper_status = QLabel()
            runtime_status = QLabel()
            translation_status = QLabel()
            form.addRow("Whisper 모델", whisper_status)
            form.addRow("FFmpeg / ffprobe", runtime_status)
            form.addRow("로컬 번역 모델", translation_status)
            form.addRow("데이터 폴더", QLabel(str(self._paths.root)))
            layout.addLayout(form)
            actions = QHBoxLayout()
            managed_models = ["tiny", "base", "small", "medium", "large-v3"]
            selected_model = str(self._settings.transcription.get("model", "base"))
            model_choice = self._combo(managed_models, managed_models.index(selected_model) if selected_model in managed_models else 1)
            install_whisper = QPushButton("Whisper 모델 준비")
            delete_whisper = QPushButton("선택 모델 삭제")
            install_ffmpeg = QPushButton("FFmpeg 준비")
            install_local = QPushButton("로컬 번역 준비")
            actions.addWidget(model_choice)
            actions.addWidget(install_whisper)
            actions.addWidget(delete_whisper)
            actions.addWidget(install_ffmpeg)
            actions.addWidget(install_local)
            layout.addLayout(actions)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
            buttons.rejected.connect(dialog.reject)
            layout.addWidget(buttons)

            def refresh() -> None:
                whisper_root = application.paths.root / "models" / "whisper"
                installed = [path.name.removeprefix("models--Systran--faster-whisper-") for path in whisper_root.glob("models--Systran--faster-whisper-*")] if whisper_root.is_dir() else []
                whisper_status.setText(", ".join(installed) if installed else "설치된 모델 없음")
                runtime_root = application.paths.root / "runtime" / "ffmpeg"
                runtime_status.setText("준비됨" if any(runtime_root.rglob("ffprobe.exe")) else "설치 필요")
                translation_root = application.paths.root / "models" / "translation"
                translation_status.setText("준비됨" if any(translation_root.rglob("*.gguf")) else "설치 필요")

            progress_bar = QProgressBar()
            progress_bar.setRange(0, 100)
            progress_bar.setValue(0)
            progress_bar.setVisible(False)
            layout.addWidget(progress_bar)

            def select_whisper_model(model_id: str) -> None:
                selectable_models = ["small", "base", "medium", "large-v3"]
                if model_id in selectable_models:
                    self.model.setCurrentIndex(selectable_models.index(model_id))
                    self.statusBar().showMessage(f"자막 생성에 사용할 Whisper 모델: {model_id}")

            model_choice.currentTextChanged.connect(select_whisper_model)

            def perform(label: str, target: str) -> None:
                worker = PreparationWorker(self._paths, target, model_choice.currentText())
                self._workers.append(worker)
                dialog.setEnabled(False)
                progress_bar.setVisible(True)
                progress_bar.setValue(0)
                self.statusBar().showMessage(f"{label} 준비 중…")

                def report(stage: str, percent: int) -> None:
                    progress_bar.setValue(percent)
                    progress_bar.setFormat(f"{stage} {percent}%")
                    self.statusBar().showMessage(f"{stage} ({percent}%)")

                def completed(_completed_target: str) -> None:
                    refresh()
                    self.statusBar().showMessage(f"{label} 완료")

                def failed(message: str) -> None:
                    QMessageBox.warning(dialog, f"{label} 실패", message)

                def released() -> None:
                    if worker in self._workers:
                        self._workers.remove(worker)
                    dialog.setEnabled(True)
                    progress_bar.setVisible(False)

                worker.progress.connect(report)
                worker.completed.connect(completed)
                worker.failed.connect(failed)
                worker.finished.connect(released)
                worker.start()

            def delete_selected_model() -> None:
                model_id = model_choice.currentText()
                target = application.paths.root / "models" / "whisper" / f"models--Systran--faster-whisper-{model_id}"
                if not target.is_dir():
                    QMessageBox.information(dialog, "모델 삭제", f"{model_id} 모델은 설치되어 있지 않습니다.")
                    return
                confirmed = QMessageBox.question(
                    dialog, "모델 삭제", f"{model_id} 모델 캐시를 삭제할까요? 다음 생성 시 다시 다운로드됩니다.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                ) == QMessageBox.StandardButton.Yes
                if not confirmed:
                    return
                try:
                    import shutil

                    shutil.rmtree(target)
                    refresh()
                    self.statusBar().showMessage(f"{model_id} 모델 삭제 완료")
                except OSError as exc:
                    QMessageBox.warning(dialog, "모델 삭제 실패", str(exc))

            install_whisper.clicked.connect(lambda: perform("Whisper 모델", "whisper"))
            delete_whisper.clicked.connect(delete_selected_model)
            install_ffmpeg.clicked.connect(lambda: perform("FFmpeg", "ffmpeg"))
            install_local.clicked.connect(lambda: perform("로컬 번역", "translation"))
            refresh()
            dialog.exec()

        def _open_glossary(self) -> None:
            from PySide6.QtWidgets import QDialog, QLineEdit, QTableWidget, QTableWidgetItem

            from whisper_subtitle.application.paths import AppPaths
            from whisper_subtitle.persistence.database import Database

            paths = AppPaths.discover()
            paths.ensure()
            database = Database(paths.database_file)
            dialog = QDialog(self)
            dialog.setWindowTitle("한국어 번역 용어집")
            dialog.resize(650, 460)
            layout = QVBoxLayout(dialog)
            form = QHBoxLayout()
            source = QLineEdit()
            source.setPlaceholderText("원문 용어")
            target = QLineEdit()
            target.setPlaceholderText("한국어 용어")
            add = QPushButton("추가")
            form.addWidget(source)
            form.addWidget(target)
            form.addWidget(add)
            layout.addLayout(form)
            table = QTableWidget(0, 2)
            table.setHorizontalHeaderLabels(["원문", "한국어"])
            layout.addWidget(table)
            remove = QPushButton("선택 삭제")
            layout.addWidget(remove)

            def refresh() -> None:
                rows = database.glossary_rows("en", "ko")
                table.setRowCount(len(rows))
                for row_index, row in enumerate(rows):
                    first = QTableWidgetItem(str(row["source_term"]))
                    first.setData(Qt.ItemDataRole.UserRole, int(row["id"]))
                    table.setItem(row_index, 0, first)
                    table.setItem(row_index, 1, QTableWidgetItem(str(row["target_term"])))

            def add_entry() -> None:
                if source.text().strip() and target.text().strip():
                    database.add_glossary("en", "ko", source.text().strip(), target.text().strip())
                    source.clear()
                    target.clear()
                    refresh()

            def delete_entry() -> None:
                selected = table.selectedItems()
                if selected:
                    item = table.item(selected[0].row(), 0)
                    if item is not None:
                        database.delete_glossary(int(item.data(Qt.ItemDataRole.UserRole)))
                        refresh()

            add.clicked.connect(add_entry)
            remove.clicked.connect(delete_entry)
            refresh()
            dialog.exec()
            database.close()

        def _export_diagnostics(self) -> None:
            from whisper_subtitle.application.paths import AppPaths
            from whisper_subtitle.diagnostics.system import (
                collect_managed_state,
                export_bundle,
                verify_database,
            )

            target, _ = QFileDialog.getSaveFileName(self, "진단 ZIP 저장", "diagnostics.zip", "ZIP archive (*.zip)")
            if not target:
                return
            paths = AppPaths.discover()
            paths.ensure()
            runtime: dict[str, object] = {
                "whisper_available": importlib.util.find_spec("faster_whisper") is not None,
                "database_writable": verify_database(paths.database_file),
                **collect_managed_state(paths.root),
            }
            export_bundle(Path(target), runtime)
            self.statusBar().showMessage(f"진단 ZIP 저장됨: {target}")

        def _check_for_updates(self) -> None:
            from whisper_subtitle.application.updates import UpdateCheckError, check_for_update

            try:
                update = check_for_update("1.0.0")
            except UpdateCheckError as exc:
                QMessageBox.warning(self, "업데이트 확인 실패", str(exc))
                return
            if not update.available:
                QMessageBox.information(self, "업데이트", "현재 설치된 버전이 최신입니다.")
                return
            message = f"새 버전 {update.latest}을 사용할 수 있습니다.\n\n{update.notes[:1000]}"
            QMessageBox.information(self, "업데이트 사용 가능", message)
            if update.release_url:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices

                QDesktopServices.openUrl(QUrl(update.release_url))

        def _add_paths(self, paths: list[Path]) -> None:
            existing = {
                item.data(0, Qt.ItemDataRole.UserRole)
                for index in range(self.queue.topLevelItemCount())
                if (item := self.queue.topLevelItem(index)) is not None
            }
            for path in paths:
                if not path.is_file() or path.suffix.lower() not in VIDEO_EXTENSIONS | AUDIO_EXTENSIONS:
                    continue
                if str(path) in existing:
                    continue
                item = QTreeWidgetItem([path.name, "확인 전", "대기 중", ""])
                item.setData(0, Qt.ItemDataRole.UserRole, str(path))
                item.setToolTip(0, str(path))
                self.queue.addTopLevelItem(item)
                bar = QProgressBar()
                bar.setRange(0, 100)
                bar.setValue(0)
                bar.setTextVisible(True)
                bar.setFormat("0%")
                self.queue.setItemWidget(item, 3, bar)
                try:
                    self._job_by_item[id(item)] = self._jobs.add(str(path))
                except ValueError:
                    self.queue.takeTopLevelItem(self.queue.indexOfTopLevelItem(item))
            self.drop_label.setVisible(self.queue.topLevelItemCount() == 0)
            self._refresh_runtime_status()

        def _select_audio_for_selected(self) -> None:
            items = self.queue.selectedItems()
            if len(items) != 1:
                QMessageBox.information(self, "오디오 트랙 선택", "오디오 트랙을 선택할 파일 하나를 고르세요.")
                return
            item = items[0]
            path = Path(str(item.data(0, Qt.ItemDataRole.UserRole)))
            self.statusBar().showMessage(f"오디오 트랙을 분석 중입니다: {path.name}")
            stream_index = self._select_audio_stream(path)
            if stream_index is not None:
                item.setData(0, Qt.ItemDataRole.UserRole + 1, stream_index)
                self.statusBar().showMessage(f"{path.name}: 오디오 트랙 #{stream_index} 선택됨")

        def _restore_jobs(self) -> None:
            from whisper_subtitle.jobs.state import JobState

            for job in self._jobs.recover():
                source = Path(job.source)
                if not source.is_file():
                    continue
                state = "복구됨 — 대기 중" if job.state == JobState.QUEUED else f"복구됨 — {job.state.value}"
                item = QTreeWidgetItem([source.name, "확인 전", state])
                item.setData(0, Qt.ItemDataRole.UserRole, str(source))
                item.setToolTip(0, str(source))
                self.queue.addTopLevelItem(item)
                self._job_by_item[id(item)] = job

        def _select_audio_stream(self, path: Path) -> int | None:
            """Ask only when a media file has multiple usable audio streams."""
            try:
                application = SubtitleApplication(self._paths)
                application.prepare_media_runtime()
                streams = application.probe.probe(path).audio_streams
            except RuntimeError:
                return None
            if len(streams) < 2:
                return streams[0].index if streams else None
            labels = [
                f"#{stream.index} · {stream.language or '언어 미상'} · {stream.codec} · {stream.channels or '?'}ch"
                + (" · 기본" if stream.default else "")
                for stream in streams
            ]
            chosen, accepted = QInputDialog.getItem(self, "오디오 트랙 선택", f"{path.name}에서 사용할 오디오 트랙", labels, 0, False)
            return streams[labels.index(chosen)].index if accepted else None

        def _remove_selected(self) -> None:
            for item in self.queue.selectedItems():
                job = self._job_by_item.get(id(item))
                if job is not None:
                    try:
                        self._jobs.remove(job)
                    except ValueError:
                        self.statusBar().showMessage("진행 중인 작업은 취소한 뒤 제거할 수 있습니다.")
                        continue
                self.queue.takeTopLevelItem(self.queue.indexOfTopLevelItem(item))
                self._job_by_item.pop(id(item), None)
            self.drop_label.setVisible(self.queue.topLevelItemCount() == 0)
            self._refresh_runtime_status()

        def _clear_queue(self) -> None:
            if self.queue.topLevelItemCount() == 0:
                return
            if any(worker.isRunning() for worker in self._workers_by_item.values()):
                QMessageBox.information(self, "전체 삭제", "진행 중인 작업이 있습니다. 전체 중지 후 다시 시도하세요.")
                return
            confirmed = QMessageBox.question(
                self,
                "대기열 전체 삭제",
                "대기열의 모든 작업을 삭제할까요? 원본 미디어와 생성된 자막 파일은 삭제되지 않습니다.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) == QMessageBox.StandardButton.Yes
            if not confirmed:
                return
            for index in reversed(range(self.queue.topLevelItemCount())):
                item = self.queue.topLevelItem(index)
                if item is None:
                    continue
                job = self._job_by_item.pop(id(item), None)
                if job is not None:
                    if job.state.value in {"queued", "paused"}:
                        self._jobs.request_cancel(job)
                    try:
                        self._jobs.remove(job)
                    except ValueError:
                        self._job_by_item[id(item)] = job
                        continue
                self.queue.takeTopLevelItem(index)
            self.drop_label.setVisible(self.queue.topLevelItemCount() == 0)
            self._refresh_runtime_status()
            self.statusBar().showMessage("대기열을 모두 삭제했습니다.")

        def _move_selected(self, offset: int) -> None:
            items = self.queue.selectedItems()
            if len(items) != 1:
                self.statusBar().showMessage("순서를 바꿀 작업 하나를 선택하세요.")
                return
            item = items[0]
            current = self.queue.indexOfTopLevelItem(item)
            target = max(0, min(self.queue.topLevelItemCount() - 1, current + offset))
            if target == current:
                return
            self.queue.takeTopLevelItem(current)
            self.queue.insertTopLevelItem(target, item)
            self.queue.setCurrentItem(item)
            if (job := self._job_by_item.get(id(item))) is not None:
                self._jobs.move(job, offset)

        def _toggle_selected_pause(self) -> None:
            for item in self.queue.selectedItems():
                worker = self._workers_by_item.get(id(item))
                if worker is not None and worker.isRunning():
                    paused = worker.toggle_pause()
                    item.setText(2, "일시정지" if paused else "처리 중")
                    if (job := self._job_by_item.get(id(item))) is not None:
                        self._jobs.request_pause(job) if paused else self._jobs.resume(job)

        def _cancel_selected(self) -> None:
            for item in self.queue.selectedItems():
                worker = self._workers_by_item.get(id(item))
                if worker is not None and worker.isRunning():
                    worker.request_cancel()
                    item.setText(2, "취소 요청")
                    if (job := self._job_by_item.get(id(item))) is not None:
                        self._jobs.request_cancel(job)

        def _stop_all(self) -> None:
            self._jobs.cancel_all()
            for item in (self.queue.topLevelItem(index) for index in range(self.queue.topLevelItemCount())):
                if item is None:
                    continue
                worker = self._workers_by_item.get(id(item))
                if worker is not None and worker.isRunning():
                    worker.request_cancel()
                    item.setText(2, "취소 요청")
                elif (job := self._job_by_item.get(id(item))) is not None and job.state.value == "cancelled":
                    item.setText(2, "취소됨")
            self.start.setEnabled(False)
            self.statusBar().showMessage("대기열 전체 중지 요청됨")

        def _retry_selected(self) -> None:
            from whisper_subtitle.jobs.state import JobState

            retried = 0
            for item in self.queue.selectedItems():
                job = self._job_by_item.get(id(item))
                if job is not None and job.state == JobState.FAILED:
                    self._jobs.set_state(job, JobState.QUEUED)
                    job.error = None
                    self._jobs.update_checkpoint(job, 0.0, stage="queued")
                    item.setText(2, "대기 중")
                    item.setToolTip(2, "")
                    retried += 1
            if retried:
                self._save_settings()
                formats = [name for selected, name in ((self.srt.isChecked(), "srt"), (self.vtt.isChecked(), "vtt"), (self.txt.isChecked(), "txt"), (self.json.isChecked(), "json")) if selected]
                if not formats:
                    QMessageBox.warning(self, "내보내기 형식 필요", "최소 하나의 내보내기 형식을 선택하세요.")
                    self._enable_start_if_ready()
                    return
                self.start.setEnabled(False)
                self.statusBar().showMessage(f"{retried}개 실패 작업을 즉시 재시도합니다.")
                QTimer.singleShot(0, lambda: self._start_next_job(formats))

        def _start_jobs(self) -> None:
            self._save_settings()
            formats = [name for selected, name in ((self.srt.isChecked(), "srt"), (self.vtt.isChecked(), "vtt"), (self.txt.isChecked(), "txt"), (self.json.isChecked(), "json")) if selected]
            if not formats:
                QMessageBox.warning(self, "내보내기 형식 필요", "최소 하나의 내보내기 형식을 선택하세요.")
                return
            self.start.setEnabled(False)
            self.statusBar().showMessage("작업을 시작하는 중입니다…")
            QTimer.singleShot(0, lambda: self._start_next_job(formats))

        def _start_next_job(self, formats: list[str]) -> None:
            if self._workers_by_item:
                return
            model_names = ["small", "base", "medium", "large-v3"]
            languages = ["auto", "ko", "en", "ja", "zh"]
            devices = ["auto", "cpu", "cuda"]
            for index in range(self.queue.topLevelItemCount()):
                item = self.queue.topLevelItem(index)
                if item is None:
                    continue
                if "대기 중" not in item.text(2):
                    continue
                source = Path(str(item.data(0, Qt.ItemDataRole.UserRole)))
                item.setText(2, "준비 중")
                self._activity_started[id(item)] = monotonic()
                self._set_progress(item, 0)
                from whisper_subtitle.jobs.state import JobState

                job = self._job_by_item.get(id(item))
                if job is not None and job.state != JobState.RUNNING:
                    self._jobs.set_state(job, JobState.RUNNING)
                selected_stream = item.data(0, Qt.ItemDataRole.UserRole + 1)
                options = TranscriptionOptions(
                    model_names[self.model.currentIndex()], languages[self.language.currentIndex()],
                    devices[self.device.currentIndex()], audio_stream_index=int(selected_stream) if selected_stream is not None else None,
                )
                output_directory = self._custom_output_directory if self.output.currentIndex() == 1 and self._custom_output_directory else source.parent
                worker = TranscriptionWorker(source, output_directory, options, formats)
                worker.collision_policy = ["skip", "rename", "overwrite"][self.collision.currentIndex()]
                if self.translation.isChecked():
                    try:
                        if self.translation_provider.currentIndex() == 0:
                            worker.translation_config = ("local", "", "", "qwen3-1.7b-q8")
                        else:
                            worker.translation_config = (
                                "remote", str(self._settings.translation["base_url"]),
                                self._settings.translation_api_key(), str(self._settings.translation["model"]),
                            )
                    except RuntimeError as exc:
                        item.setText(2, "실패")
                        item.setToolTip(2, str(exc))
                        continue
                worker.completed.connect(lambda source_name, language, row=item: self._finished(row, source_name, language))
                worker.failed.connect(lambda source_name, message, row=item: self._failed(row, source_name, message))
                worker.cancelled.connect(lambda source_name, row=item: self._cancelled(row, source_name))
                worker.stage.connect(lambda source_name, stage, row=item: self._stage(row, source_name, stage))
                worker.progress.connect(lambda source_name, percent, detail, row=item: self._progress(row, source_name, percent, detail))
                worker.finished.connect(lambda current=worker, row=item: self._release_worker(row, current))
                self._workers.append(worker)
                self._workers_by_item[id(item)] = worker
                worker.start()
                self.start.setEnabled(False)
                return
            self._enable_start_if_ready()

        def _finished(self, item: QTreeWidgetItem, source: str, language: str) -> None:
            item.setText(2, f"완료 ({language})")
            self._activity_started.pop(id(item), None)
            self._set_progress(item, 100)
            widget = self.queue.itemWidget(item, 3)
            if isinstance(widget, QProgressBar):
                widget.setFormat("완료 · 100%")
            from whisper_subtitle.jobs.state import JobState

            if (job := self._job_by_item.get(id(item))) is not None:
                self._jobs.update_checkpoint(job, 1.0, stage="completed")
                self._jobs.set_state(job, JobState.COMPLETED)
            self.statusBar().showMessage(f"자막 생성 완료: {Path(source).name}")
            self._enable_start_if_ready()

        def _failed(self, item: QTreeWidgetItem, source: str, message: str) -> None:
            item.setText(2, "실패")
            item.setToolTip(2, message)
            self._stop_activity(item, "실패")
            from whisper_subtitle.jobs.state import JobState

            if (job := self._job_by_item.get(id(item))) is not None:
                job.error = message
                self._jobs.set_state(job, JobState.FAILED)
            self.statusBar().showMessage(f"작업 실패: {Path(source).name} — {message}")
            QMessageBox.warning(self, "자막 생성 실패", f"{Path(source).name}\n\n{message}")
            self._enable_start_if_ready()

        def _cancelled(self, item: QTreeWidgetItem, source: str) -> None:
            item.setText(2, "취소됨")
            self._stop_activity(item, "취소됨")
            self.statusBar().showMessage(f"작업 취소됨: {Path(source).name}")
            self._enable_start_if_ready()

        def _progress(self, item: QTreeWidgetItem, source: str, percent: int, detail: str) -> None:
            item.setText(2, detail)
            self._set_progress(item, percent)
            if (job := self._job_by_item.get(id(item))) is not None:
                stage = "translation" if "번역" in detail else "transcription"
                self._jobs.update_checkpoint(job, percent / 100, stage=stage)

        def _stage(self, item: QTreeWidgetItem, source: str, stage: str) -> None:
            item.setText(2, stage)
            widget = self.queue.itemWidget(item, 3)
            if isinstance(widget, QProgressBar):
                widget.setRange(0, 0)
                widget.setFormat("준비 중")
            self.statusBar().showMessage(f"{Path(source).name}: {stage}")

        def _set_progress(self, item: QTreeWidgetItem, percent: int) -> None:
            value = max(0, min(100, percent))
            self._progress_by_item[id(item)] = value
            widget = self.queue.itemWidget(item, 3)
            if isinstance(widget, QProgressBar):
                widget.setRange(0, 100)
                widget.setValue(value)
                widget.setFormat(f"{value}% · 진행 중 · 00:00")

        def _stop_activity(self, item: QTreeWidgetItem, label: str) -> None:
            self._activity_started.pop(id(item), None)
            self._progress_by_item.pop(id(item), None)
            widget = self.queue.itemWidget(item, 3)
            if isinstance(widget, QProgressBar):
                current_value = widget.value() if widget.maximum() else 0
                widget.setRange(0, 100)
                widget.setValue(max(0, current_value))
                widget.setFormat(label)

        def _refresh_activity_indicators(self) -> None:
            self._activity_tick = (self._activity_tick + 1) % 4
            for index in range(self.queue.topLevelItemCount()):
                item = self.queue.topLevelItem(index)
                if item is None or id(item) not in self._workers_by_item:
                    continue
                started = self._activity_started.get(id(item))
                widget = self.queue.itemWidget(item, 3)
                if started is None or not isinstance(widget, QProgressBar):
                    continue
                elapsed = int(monotonic() - started)
                elapsed_label = f"{elapsed // 60:02}:{elapsed % 60:02}"
                dots = "." * (self._activity_tick + 1)
                if widget.maximum() == 0:
                    widget.setFormat(f"처리 중{dots} · {elapsed_label}")
                    continue
                value = self._progress_by_item.get(id(item), widget.value())
                widget.setFormat(f"{value}% · 진행 중{dots} · {elapsed_label}")

        def _release_worker(self, item: QTreeWidgetItem, worker: TranscriptionWorker) -> None:
            if worker in self._workers:
                self._workers.remove(worker)
            self._workers_by_item.pop(id(item), None)
            self._activity_started.pop(id(item), None)
            self._progress_by_item.pop(id(item), None)
            formats = [name for selected, name in ((self.srt.isChecked(), "srt"), (self.vtt.isChecked(), "vtt"), (self.txt.isChecked(), "txt"), (self.json.isChecked(), "json")) if selected]
            if formats:
                self._start_next_job(formats)

        def _enable_start_if_ready(self) -> None:
            self.start.setEnabled(not self._initial_preparation_pending and importlib.util.find_spec("faster_whisper") is not None and any(
                item is not None and item.text(2) == "대기 중"
                for index in range(self.queue.topLevelItemCount())
                if (item := self.queue.topLevelItem(index)) is not None
            ))

        def closeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
            self._database.close()
            super().closeEvent(event)

        def dragEnterEvent(self, event) -> None:  # type: ignore[no-untyped-def]
            if event.mimeData().hasUrls():
                event.acceptProposedAction()

        def dropEvent(self, event) -> None:  # type: ignore[no-untyped-def]
            paths: list[Path] = []
            for url in event.mimeData().urls():
                path = Path(url.toLocalFile())
                if path.is_dir():
                    paths.extend(self.media_extensions.scan(path, recursive=True))
                elif path.is_file():
                    paths.append(path)
            self._add_paths(paths)
            event.acceptProposedAction()

    app = QApplication([])
    resources_root = Path(getattr(sys, "_MEIPASS", Path(__file__).parents[3])) / "resources"
    app.setWindowIcon(QIcon(str(resources_root / "app-icon.ico")))
    app.setFont(QFont("Segoe UI", 10))
    window = SubtitleWindow()
    window.show()
    return app.exec()
