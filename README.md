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

For the validated local setup, run `./scripts/bootstrap.ps1`; use
`./scripts/run.ps1` to launch the GUI and `./scripts/test.ps1 -E2E` for the
full local verification suite.

For a release candidate, run `./scripts/release.ps1 -CleanPcMediaFile <media path>`.
It builds both distributions and verifies the packaged EXE in a new, isolated
Windows application-data profile, without using any pre-existing app cache.

The core pipeline is usable without GUI or model packages for deterministic subtitle processing and
remote translation adapters. `faster-whisper` is intentionally optional so the application can start
and provide actionable diagnostics before the model runtime is installed.

The GUI can optionally create Korean subtitles through an OpenAI-compatible translation provider.
Configure its base URL, model and API key in **번역 Provider 설정**. Translation is disabled until all
three are configured; the API key is protected with Windows DPAPI and only subtitle text is sent.

## Privacy

Media and transcript data stay local. Remote translation is opt-in and sends only subtitle text.
Secrets are stored with Windows DPAPI when available; the non-Windows fallback is deliberately refused
for production use rather than silently storing API keys in plaintext.

## Distribution

The release workflow creates a GUI-only Windows onedir application, a portable ZIP and
an Inno Setup installer. `THIRD_PARTY_NOTICES.md` lists bundled and catalog-managed
components; model weights are downloaded separately and are not embedded in the executable.
