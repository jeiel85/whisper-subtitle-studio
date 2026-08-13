param(
    [string]$Python = "3.11",
    [Parameter(Mandatory)]
    [string]$CleanPcMediaFile
)

$ErrorActionPreference = "Stop"
.\scripts\test.ps1 -Python $Python -E2E
.\scripts\build.ps1 -Python $Python -Output output -Installer
.\scripts\portable.ps1
.\scripts\clean-pc-test.ps1 -ApplicationDirectory output\WhisperSubtitleStudio -MediaFile $CleanPcMediaFile -Transcribe -LocalTranslation
Get-FileHash output\WhisperSubtitleStudio-1.0.0-Setup.exe,output\WhisperSubtitleStudio-Portable.zip -Algorithm SHA256 |
    ForEach-Object { "$($_.Hash)  $($_.Path | Split-Path -Leaf)" } | Set-Content output\SHA256SUMS.txt
