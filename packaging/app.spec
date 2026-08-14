from pathlib import Path

import faster_whisper

project_root = Path(SPECPATH).parent
faster_whisper_assets = Path(faster_whisper.__file__).parent / "assets"

a = Analysis(
    [str(project_root / "src" / "whisper_subtitle" / "__main__.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=[
        (str(project_root / "resources"), "resources"),
        (str(faster_whisper_assets), "faster_whisper/assets"),
    ],
    hiddenimports=[
        "PySide6",
        "PySide6.QtWidgets",
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="WhisperSubtitleStudio",
    console=False,
    icon=str(project_root / "resources" / "app-icon.ico"),
)
coll = COLLECT(exe, a.binaries, a.datas, name="WhisperSubtitleStudio")
