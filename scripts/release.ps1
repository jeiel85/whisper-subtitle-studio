param([string]$Python = "3.11")

$ErrorActionPreference = "Stop"
.\scripts\test.ps1 -Python $Python -E2E
.\scripts\build.ps1 -Python $Python -Output output -Installer
.\scripts\portable.ps1
Get-FileHash output\WhisperSubtitleStudio-0.1.0-Setup.exe,output\WhisperSubtitleStudio-Portable.zip -Algorithm SHA256 |
    ForEach-Object { "$($_.Hash)  $($_.Path | Split-Path -Leaf)" } | Set-Content output\SHA256SUMS.txt
