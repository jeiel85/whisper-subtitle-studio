param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)

$ErrorActionPreference = "Stop"
$python = if (Test-Path -LiteralPath .\.venv\Scripts\python.exe) { ".\.venv\Scripts\python.exe" } else { "py" }
if ($python -eq "py") { & py -3.11 -m whisper_subtitle @Arguments } else { & $python -m whisper_subtitle @Arguments }
