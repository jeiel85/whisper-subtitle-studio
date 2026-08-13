# Whisper Subtitle Studio

Local-first Windows 10/11 desktop application for creating source and Korean subtitles from media.

## Quick start

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,stt,gui]"
python -m whisper_subtitle --help
python -m whisper_subtitle probe .\sample.mp4
python -m whisper_subtitle transcribe .\sample.mp4 --output-dir .\output
```

The core pipeline is usable without GUI or model packages for deterministic subtitle processing and
remote translation adapters. `faster-whisper` is intentionally optional so the application can start
and provide actionable diagnostics before the model runtime is installed.

## Privacy

Media and transcript data stay local. Remote translation is opt-in and sends only subtitle text.
Secrets are stored with Windows DPAPI when available; the non-Windows fallback is deliberately refused
for production use rather than silently storing API keys in plaintext.

