from whisper_subtitle.util.process import hidden_window_kwargs


def test_hidden_window_kwargs_is_safe_on_every_platform() -> None:
    kwargs = hidden_window_kwargs()
    assert set(kwargs) <= {"creationflags"}
    assert all(isinstance(value, int) for value in kwargs.values())
