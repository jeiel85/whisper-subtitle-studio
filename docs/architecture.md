# Architecture

The application is divided into GUI-independent domain, application services, and adapters. Domain
models use integer milliseconds and never import PySide6, SQLite, FFmpeg, or model runtimes. The CLI
and future GUI call the same `SubtitleApplication` service. Optional integrations fail with a typed,
actionable error when their dependency is not installed.

## Data flow

`MediaScanner` discovers candidates, `MediaProbe` validates streams, `FasterWhisperEngine` produces
segments, subtitle post-processing normalizes timing, and atomic writers publish completed files.
Translation chunks carry context but return only source segment IDs; `TranslationQA` checks count,
protected tokens, and glossary rules before a translated result is accepted.

