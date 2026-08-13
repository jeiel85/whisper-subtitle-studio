from __future__ import annotations

from pathlib import Path

from whisper_subtitle.media.probe import MediaProbe
from whisper_subtitle.media.scanner import MediaScanner
from whisper_subtitle.persistence.project import SubtitleProject
from whisper_subtitle.subtitle.format import post_process
from whisper_subtitle.subtitle.io import write_subtitles
from whisper_subtitle.transcription.engine import FasterWhisperEngine, TranscriptionOptions


class SubtitleApplication:
    def __init__(self) -> None:
        self.scanner = MediaScanner()
        self.probe = MediaProbe()
        self.transcriber = FasterWhisperEngine()

    def transcribe(self, source: Path, output_dir: Path, options: TranscriptionOptions,
                   formats: tuple[str, ...] = ("srt",)) -> list[Path]:
        result = self.transcriber.transcribe(source, options)
        outputs = []
        for fmt in formats:
            target = output_dir / f"{source.stem}.{result.language}.{fmt}"
            write_subtitles(target, post_process(result.segments), fmt)
            outputs.append(target)
        project = SubtitleProject(source, result.language, result.segments)
        project.save(output_dir / f"{source.stem}.subtitle-project.json")
        return outputs
