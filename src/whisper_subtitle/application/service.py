from __future__ import annotations

import json
import shutil
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from whisper_subtitle.application.paths import AppPaths
from whisper_subtitle.domain.models import SubtitleSegment
from whisper_subtitle.media.audio import AudioExtractionError, choose_audio_stream, extract_pcm
from whisper_subtitle.media.probe import MediaProbe
from whisper_subtitle.media.scanner import MediaScanner
from whisper_subtitle.models.manager import WhisperModelManager
from whisper_subtitle.persistence.database import Database
from whisper_subtitle.persistence.project import SubtitleProject, project_path
from whisper_subtitle.runtime.manager import RuntimeManager, load_runtime_specs
from whisper_subtitle.subtitle.format import post_process
from whisper_subtitle.subtitle.io import write_subtitles
from whisper_subtitle.subtitle.naming import resolve_collision, subtitle_path
from whisper_subtitle.transcription.engine import FasterWhisperEngine, TranscriptionOptions
from whisper_subtitle.translation.models import TranslationModelManager
from whisper_subtitle.translation.pipeline import TranslationQA, select_for_review
from whisper_subtitle.translation.providers import TranslationProvider
from whisper_subtitle.translation.service import TranslationService


class SubtitleApplication:
    def __init__(self, paths: AppPaths | None = None) -> None:
        self.paths = paths or AppPaths.discover()
        self.paths.ensure()
        self.scanner = MediaScanner()
        resources_root = Path(getattr(sys, "_MEIPASS", Path(__file__).parents[3])) / "resources"
        self._resources_root = resources_root
        self.runtime = RuntimeManager(self.paths.root / "runtime")
        self._runtime_specs = load_runtime_specs(resources_root / "catalog" / "runtimes.json")
        self.probe = MediaProbe()
        self.models = WhisperModelManager(
            self.paths.root / "models" / "whisper",
            resources_root / "catalog" / "whisper_models.json",
        )
        self.translation_models = TranslationModelManager(
            self.paths.root / "models" / "translation",
            resources_root / "catalog" / "translation_models.json",
        )
        self.transcriber = FasterWhisperEngine()

    def prepare_media_runtime(self, progress_callback: Callable[[float], None] | None = None) -> Path:
        """Install the verified, private FFmpeg runtime and return its bin directory."""
        installed = self.runtime.install_zip(self._runtime_specs["ffmpeg"], progress_callback)
        ffprobe = self.runtime.find_required_file(installed, "ffprobe.exe")
        self.probe = MediaProbe(str(ffprobe))
        return ffprobe.parent

    def prepare_llama_runtime(self, progress_callback: Callable[[float], None] | None = None) -> Path:
        installed = self.runtime.install_zip(self._runtime_specs["llama_server"], progress_callback)
        return self.runtime.find_required_file(installed, "llama-server.exe")

    def prepare_transcription_assets(self, model_id: str, progress_callback: Callable[[str, float], None] | None = None) -> Path:
        """Install the media runtime and selected Whisper model before the first job."""
        if progress_callback is None:
            self.prepare_media_runtime()
            return self.models.ensure(model_id)
        self.prepare_media_runtime(lambda value: progress_callback("FFmpeg 다운로드", value))
        return self.models.ensure(model_id, lambda value: progress_callback(f"Whisper {model_id} 다운로드", value))

    def transcribe(self, source: Path, output_dir: Path, options: TranscriptionOptions,
                   formats: tuple[str, ...] = ("srt",), collision_policy: str = "skip",
                   stage_callback: Callable[[str], None] | None = None) -> list[Path]:
        existing_project = project_path(source, output_dir)
        if collision_policy == "skip" and existing_project.exists():
            if stage_callback:
                stage_callback("기존 자막 프로젝트가 있어 재생성하지 않고 건너뜀")
            return []
        if stage_callback:
            stage_callback("FFmpeg 실행 환경 확인 중")
        ffmpeg_bin = self.prepare_media_runtime()
        try:
            if stage_callback:
                stage_callback("미디어 정보와 오디오 트랙 분석 중")
            media = self.probe.probe(source)
            stream = next(
                (item for item in media.audio_streams if item.index == options.audio_stream_index), None
            ) if options.audio_stream_index is not None else choose_audio_stream(
                media.audio_streams, None if options.language == "auto" else options.language
            )
            if stream is None:
                raise AudioExtractionError(f"audio stream {options.audio_stream_index} does not exist")
        except (AudioExtractionError, RuntimeError) as exc:
            raise RuntimeError(f"media audio preparation failed: {exc}") from exc
        temporary_dir: Path | None = None
        transcription_source = source
        if len(media.audio_streams) > 1 or options.audio_stream_index is not None:
            if stage_callback:
                stage_callback("선택한 오디오 트랙 추출 중")
            temporary_dir = Path(tempfile.mkdtemp(prefix="audio-", dir=self.paths.root / "cache"))
            transcription_source = extract_pcm(str(ffmpeg_bin / "ffmpeg.exe"), source, stream, temporary_dir / "selected.wav")
        if stage_callback:
            stage_callback("Whisper 모델 파일 확인 및 로드 중")
        options = TranscriptionOptions(**{
            **options.__dict__, "download_root": self.paths.root / "models" / "whisper",
            "model_path": self.models.ensure(options.model),
        })
        try:
            if stage_callback:
                stage_callback("음성 인식 및 자막 구간 분석 중")
            result = self.transcriber.transcribe(transcription_source, options)
        finally:
            if temporary_dir:
                shutil.rmtree(temporary_dir, ignore_errors=True)
        outputs = []
        for fmt in formats:
            if stage_callback:
                stage_callback(f"{fmt.upper()} 자막 파일 저장 중")
            target = resolve_collision(subtitle_path(source, result.language, fmt, output_dir), collision_policy)
            if target is None:
                continue
            write_subtitles(target, post_process(result.segments), fmt)
            outputs.append(target)
        if stage_callback:
            stage_callback("자막 프로젝트 데이터 저장 중")
        project = SubtitleProject(source, result.language, result.segments)
        project.save(project_path(source, output_dir))
        return outputs

    def retranscribe_segment(
        self, source: Path, segment: SubtitleSegment, options: TranscriptionOptions
    ) -> SubtitleSegment:
        """Run Whisper only for one selected subtitle interval and retain its timeline slot."""
        ffmpeg_bin = self.prepare_media_runtime()
        media = self.probe.probe(source)
        stream = choose_audio_stream(
            media.audio_streams, None if options.language == "auto" else options.language
        )
        temporary_dir = Path(tempfile.mkdtemp(prefix="segment-", dir=self.paths.root / "cache"))
        try:
            audio = extract_pcm(
                str(ffmpeg_bin / "ffmpeg.exe"), source, stream, temporary_dir / "segment.wav",
                segment.start_ms, segment.end_ms,
            )
            result = self.transcriber.transcribe(
                audio,
                TranscriptionOptions(**{
                    **options.__dict__,
                    "download_root": self.paths.root / "models" / "whisper",
                    "model_path": self.models.ensure(options.model),
                    "duration_ms": segment.duration_ms,
                }),
            )
            text = " ".join(item.source_text.strip() for item in result.segments).strip()
            if not text:
                raise RuntimeError("Whisper returned no text for the selected interval")
            confidences = [item.confidence for item in result.segments if item.confidence is not None]
            return SubtitleSegment(
                segment.id, segment.start_ms, segment.end_ms, text, result.language,
                None, sum(confidences) / len(confidences) if confidences else None,
                flags=segment.flags,
            )
        finally:
            shutil.rmtree(temporary_dir, ignore_errors=True)

    async def translate_project(
        self, project_path: Path, provider: TranslationProvider, target_language: str = "ko",
        stage_callback: Callable[[str], None] | None = None,
        progress_callback: Callable[[str, float], None] | None = None,
    ) -> Path:
        """Translate a saved project and atomically write its target-language SRT."""
        if stage_callback:
            stage_callback("번역할 자막 프로젝트 읽는 중")
        project = SubtitleProject.load(project_path)
        database = Database(self.paths.database_file)
        try:
            if stage_callback:
                stage_callback("한국어 번역 중")
            translated = await TranslationService(provider, database).translate(
                project.segments, target_language, progress_callback=progress_callback,
            )
        finally:
            database.close()
        if stage_callback:
            stage_callback("번역 자막 파일 저장 중")
        SubtitleProject(project.source_media, project.source_language, translated).save(project_path)
        target = subtitle_path(project.source_media, target_language, "srt", project_path.parent)
        write_subtitles(target, translated, "srt")
        if stage_callback:
            stage_callback("번역 품질 검사 중")
        score, warnings = TranslationQA().score(project.segments, translated)
        qa_path = project_path.with_name(f"{project_path.stem}.{target_language}.qa.json")
        temporary = qa_path.with_suffix(qa_path.suffix + ".tmp")
        if stage_callback:
            stage_callback("번역 진단 정보 저장 중")
        temporary.write_text(json.dumps({
            "schema_version": 1,
            "source_language": project.source_language,
            "target_language": target_language,
            "score": score,
            "warnings": warnings,
            "review_segment_ids": select_for_review(project.segments, translated),
            "reviewer_mode": "selective",
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(qa_path)
        return target
