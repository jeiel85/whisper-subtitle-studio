from pathlib import Path

project_root = Path(SPECPATH).parent

a = Analysis(
    [str(project_root / "src" / "whisper_subtitle" / "__main__.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=[(str(project_root / "resources"), "resources")],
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
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="WhisperSubtitleStudio", console=False)
coll = COLLECT(exe, a.binaries, a.datas, name="WhisperSubtitleStudio")
