param([string]$Python = "3.11", [switch]$E2E)

$ErrorActionPreference = "Stop"
if ($E2E) { $env:RUN_WHISPER_E2E = "1" }
py -$Python -m ruff check src tests
py -$Python -m mypy src
py -$Python -m pytest -q
