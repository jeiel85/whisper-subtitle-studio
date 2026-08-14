from whisper_subtitle.util.process import hidden_window_creationflags


def test_hidden_window_creationflags_is_safe_on_every_platform() -> None:
    assert isinstance(hidden_window_creationflags(), int)
