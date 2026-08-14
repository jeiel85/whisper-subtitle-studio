from pathlib import Path

from whisper_subtitle.application.service import SubtitleApplication


def test_prepare_transcription_assets_prepares_runtime_before_model() -> None:
    application = object.__new__(SubtitleApplication)
    calls: list[str] = []

    class Models:
        def ensure(self, model_id: str) -> Path:
            calls.append(f"model:{model_id}")
            return Path("model")

    application.models = Models()  # type: ignore[assignment]
    application.prepare_media_runtime = lambda: calls.append("runtime")  # type: ignore[method-assign]

    assert application.prepare_transcription_assets("small") == Path("model")
    assert calls == ["runtime", "model:small"]
