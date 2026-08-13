param(
    [string]$Python = "3.11",
    [string]$Output = "output",
    [switch]$Installer
)

$ErrorActionPreference = "Stop"
py -$Python -m pip install -r requirements.lock
py -$Python -m pip install -e . --no-deps
py -$Python -m pytest
py -$Python -m PyInstaller --noconfirm --clean --distpath $Output --workpath build-pyinstaller packaging/app.spec
if ($Installer) { .\scripts\installer.ps1 -SourceDirectory "$Output\WhisperSubtitleStudio" }
