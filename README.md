# Whisper Subtitle Studio

Local-first Windows desktop software for turning video and audio into source-language subtitles and optional Korean translations.

Whisper Subtitle Studio provides both a PySide6 GUI and a command-line interface. It manages FFmpeg, Whisper, and local translation runtimes in the application's data directory, so media and transcripts can stay on the local machine. Remote translation is opt-in.

## What it does

- Transcribes video and audio with faster-whisper.
- Detects media streams with FFmpeg/ffprobe and supports recursive folder processing.
- Downloads and verifies pinned FFmpeg, Whisper, llama.cpp, and translation-model assets on demand.
- Creates SRT, WebVTT, TXT, and JSON project outputs.
- Runs a persistent job queue with progress, pause/resume, cancel, retry, and recovery support in the GUI.
- Translates subtitles to Korean with a catalog-managed local llama.cpp model or an OpenAI-compatible provider.
- Applies translation context, glossary terms, translation memory, and deterministic QA checks.
- Includes diagnostics export, Windows DPAPI-backed API-key storage, a portable build, and an installer workflow.

## Requirements

- Windows 10 or 11, x64
- Python 3.11 when running from source
- Internet access only when downloading runtimes/models or using a remote translation provider

Whisper and translation weights are not bundled in the executable. They are downloaded after the user requests them and stored under %LOCALAPPDATA%\WhisperSubtitleStudio by default.

## Quick start from source

Open PowerShell in the repository and run:

    .\scripts\bootstrap.ps1
    .\.venv\Scripts\Activate.ps1

The bootstrap script creates a Python 3.11 virtual environment, installs the verified dependency set from requirements.lock, and installs the project itself.

Launch the desktop app:

    .\scripts\run.ps1

On first launch, the app prepares FFmpeg and the selected Whisper model. You can also manage runtimes and models from the GUI's model-management screen.

## Command-line usage

Inspect a media file:

    .\scripts\run.ps1 probe .\sample.mp4

Create source subtitles:

    .\scripts\run.ps1 transcribe .\sample.mp4 --output-dir .\output

The default output is an SRT file such as sample.en.srt when English is detected. Choose another output format with --format srt, --format vtt, --format txt, or --format json.

Process a folder recursively:

    .\scripts\run.ps1 transcribe .\videos --recursive --model small

Prepare managed assets explicitly:

    .\scripts\run.ps1 prepare --ffmpeg --whisper-model small
    .\scripts\run.ps1 prepare --local-translation

The CLI can also use an OpenAI-compatible translation endpoint. The API key is read from WHISPER_SUBTITLE_TRANSLATION_API_KEY; it is never passed as a command-line argument:

    $env:WHISPER_SUBTITLE_TRANSLATION_API_KEY = "your-api-key"
    .\scripts\run.ps1 transcribe .\sample.mp4 --translate ko --translation-base-url "https://your-provider.example/v1" --translation-model "your-model"

## GUI workflow

1. Add files, folders, or drag media into the queue.
2. Choose the Whisper model, language, device, and export formats.
3. Start the job and monitor progress, pause/resume, cancel, or retry failed items.
4. Enable Korean translation using a local model or configure an OpenAI-compatible provider.
5. Review generated subtitle/project files in the selected output directory.

Supported GUI exports are SRT, WebVTT, TXT, and JSON project data. The Korean subtitle uses the .kr.srt suffix.

## Privacy

Media, audio, and transcript files remain local. A remote translation provider receives subtitle segments and translation metadata only; the original media is not uploaded. Remote translation is disabled until an endpoint, model, and API key are configured.

API keys are protected with Windows DPAPI. The application deliberately refuses to use a plaintext fallback for production secret storage outside Windows.

## Development and verification

Run the repository checks with:

    .\scripts\test.ps1

The checks cover Ruff, mypy, unit/integration tests, and the default test suite. Whisper-dependent end-to-end tests can be enabled with:

    .\scripts\test.ps1 -E2E

Useful project references:

- [Architecture](docs/architecture.md)
- [Changelog](CHANGELOG.md)
- [Third-party notices](THIRD_PARTY_NOTICES.md)

## Packaging

The release scripts build a Windows onedir application, portable ZIP, and Inno Setup installer. Model weights and runtime archives remain separate from the executable and are prepared on demand.

    .\scripts\build.ps1
    .\scripts\portable.ps1
    .\scripts\installer.ps1

For a clean-machine release check, provide a test media file to scripts/release.ps1. It builds the distributions and verifies the packaged executable in an isolated Windows application-data profile:

    .\scripts\release.ps1 -CleanPcMediaFile .\sample.mp4

## License and upstream components

Third-party runtimes, libraries, and model licenses remain applicable. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) before redistributing a build.
