from __future__ import annotations

from pathlib import Path

from whisper_subtitle.application.paths import AppPaths
from whisper_subtitle.media.probe import MediaProbe
from whisper_subtitle.media.scanner import MediaScanner
from whisper_subtitle.persistence.project import SubtitleProject
from whisper_subtitle.subtitle.format import post_process
from whisper_subtitle.subtitle.io import write_subtitles
from whisper_subtitle.subtitle.naming import resolve_collision, subtitle_path
from whisper_subtitle.transcription.engine import FasterWhisperEngine, TranscriptionOptions


class SubtitleApplication:
    def __init__(self, paths: AppPaths | None = None) -> None:
        self.paths = paths or AppPaths.discover()
        self.paths.ensure()
        self.scanner = MediaScanner()
        self.probe = MediaProbe()
        self.transcriber = FasterWhisperEngine()

    def transcribe(self, source: Path, output_dir: Path, options: TranscriptionOptions,
                   formats: tuple[str, ...] = ("srt",), collision_policy: str = "rename") -> list[Path]:
        options = TranscriptionOptions(**{**options.__dict__, "download_root": self.paths.root / "models" / "whisper"})
        result = self.transcriber.transcribe(source, options)
        outputs = []
        for fmt in formats:
            target = resolve_collision(subtitle_path(source, result.language, fmt, output_dir), collision_policy)
            if target is None:
                continue
            write_subtitles(target, post_process(result.segments), fmt)
            outputs.append(target)
        project = SubtitleProject(source, result.language, result.segments)
        project.save(output_dir / f"{source.stem}.subtitle-project.json")
        return outputs
