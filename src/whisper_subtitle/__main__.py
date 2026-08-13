from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from whisper_subtitle.application.paths import AppPaths
from whisper_subtitle.application.service import SubtitleApplication
from whisper_subtitle.transcription.engine import TranscriptionOptions
from whisper_subtitle.translation.providers import OpenAICompatibleTranslator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="whisper-subtitle-studio")
    commands = parser.add_subparsers(dest="command", required=True)
    probe = commands.add_parser("probe", help="Inspect media streams with ffprobe")
    probe.add_argument("path", type=Path)
    transcribe = commands.add_parser("transcribe", help="Create source subtitles")
    transcribe.add_argument("path", type=Path)
    transcribe.add_argument("--output-dir", type=Path)
    transcribe.add_argument("--model", default="small")
    transcribe.add_argument("--language", default="auto")
    transcribe.add_argument("--device", default="auto")
    transcribe.add_argument("--audio-stream", type=int, help="ffprobe audio stream index for multi-track media")
    transcribe.add_argument("--format", choices=("srt", "vtt", "txt", "json"), default="srt")
    transcribe.add_argument("--recursive", action="store_true")
    transcribe.add_argument("--collision", choices=("skip", "overwrite", "rename"), default="rename")
    transcribe.add_argument("--translate", choices=("ko",), help="translate source subtitles to Korean (provider configuration required)")
    transcribe.add_argument("--translation-base-url", help="opt-in OpenAI-compatible endpoint")
    transcribe.add_argument("--translation-model", help="provider model name")
    commands.add_parser("gui", help="launch the optional PySide6 desktop UI")
    return parser


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if not argv:
        from whisper_subtitle.ui.main_window import run_gui
        return run_gui()
    args = build_parser().parse_args(argv)
    if args.command == "gui":
        from whisper_subtitle.ui.main_window import run_gui
        return run_gui()
    if args.command == "probe":
        application = SubtitleApplication()
        application.prepare_media_runtime()
        info = application.probe.probe(args.path)
        print(info.to_json())
        return 0
    paths = sorted(args.path.rglob("*") if args.path.is_dir() and args.recursive else
                   args.path.glob("*") if args.path.is_dir() else [args.path])
    paths = [path for path in paths if path.is_file()]
    if not paths:
        raise SystemExit("No media files found")
    output_dir = args.output_dir or (args.path if args.path.is_dir() else args.path.parent)
    output_dir.mkdir(parents=True, exist_ok=True)
    app_paths = AppPaths.discover()
    app_paths.ensure()
    application = SubtitleApplication(app_paths)
    for path in paths:
        outputs = application.transcribe(
            path, output_dir, TranscriptionOptions(
                args.model, args.language, args.device, audio_stream_index=args.audio_stream,
            ),
            (args.format,), args.collision,
        )
        for destination in outputs:
            print(destination)
        if args.translate:
            api_key = os.environ.get("WHISPER_SUBTITLE_TRANSLATION_API_KEY")
            if not args.translation_base_url or not args.translation_model or not api_key:
                raise SystemExit("--translate requires --translation-base-url, --translation-model, and WHISPER_SUBTITLE_TRANSLATION_API_KEY")
            provider = OpenAICompatibleTranslator(args.translation_base_url, api_key, args.translation_model)
            project = output_dir / f"{path.stem}.subtitle-project.json"
            target = asyncio.run(application.translate_project(project, provider, args.translate))
            print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
