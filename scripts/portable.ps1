param(
    [string]$SourceDirectory = "output\WhisperSubtitleStudio",
    [string]$ArchivePath = "output\WhisperSubtitleStudio-Portable.zip"
)

$ErrorActionPreference = "Stop"
if (!(Test-Path -LiteralPath $SourceDirectory)) { throw "Build output not found: $SourceDirectory" }
$portableFlag = Join-Path $SourceDirectory "portable.flag"
New-Item -ItemType File -Force -Path $portableFlag | Out-Null
Compress-Archive -Path (Join-Path $SourceDirectory "*") -DestinationPath $ArchivePath -Force
Remove-Item -LiteralPath $portableFlag -Force
