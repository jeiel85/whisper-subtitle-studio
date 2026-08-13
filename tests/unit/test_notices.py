from pathlib import Path


def test_third_party_notices_cover_managed_catalogs() -> None:
    notices = (Path(__file__).parents[2] / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for name in ("PySide6", "faster-whisper", "llama.cpp", "FFmpeg", "Qwen3"):
        assert name in notices
