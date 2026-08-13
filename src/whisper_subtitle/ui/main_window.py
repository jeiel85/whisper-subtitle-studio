from __future__ import annotations


def run_gui() -> int:
    try:
        from PySide6.QtWidgets import QApplication, QLabel, QMainWindow
    except ImportError as exc:
        raise RuntimeError("PySide6 is not installed; install the [gui] extra") from exc
    app = QApplication([])
    window = QMainWindow()
    window.setWindowTitle("Whisper Subtitle Studio")
    window.setMinimumSize(960, 640)
    window.setCentralWidget(QLabel("Drop media files here, or use the CLI to start a job."))
    window.show()
    return app.exec()
