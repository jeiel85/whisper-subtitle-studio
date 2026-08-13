from pathlib import Path

from whisper_subtitle.runtime.manager import load_runtime_specs


def test_ffmpeg_catalog_is_pinned() -> None:
    catalog = Path(__file__).parents[2] / "resources" / "catalog" / "runtimes.json"
    spec = load_runtime_specs(catalog)["ffmpeg"]
    assert spec.version == "9.0.1"
    assert spec.url.startswith("https://")
    assert len(spec.sha256) == 64
