param(
    [string]$Python = "3.11",
    [string]$Output = "output"
)

$ErrorActionPreference = "Stop"
py -$Python -m pip install -e ".[dev,gui,stt]" pyinstaller
py -$Python -m pytest
py -$Python -m PyInstaller --noconfirm --clean --distpath $Output --workpath build-pyinstaller packaging/app.spec
