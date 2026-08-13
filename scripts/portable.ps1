param(
    [string]$Input = "output\WhisperSubtitleStudio",
    [string]$Output = "output\WhisperSubtitleStudio-Portable.zip"
)

$ErrorActionPreference = "Stop"
if (!(Test-Path -LiteralPath $Input)) { throw "Build output not found: $Input" }
$portableFlag = Join-Path $Input "portable.flag"
New-Item -ItemType File -Force -Path $portableFlag | Out-Null
Compress-Archive -Path (Join-Path $Input "*") -DestinationPath $Output -Force
Remove-Item -LiteralPath $portableFlag -Force
