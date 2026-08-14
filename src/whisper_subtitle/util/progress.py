from __future__ import annotations

from collections.abc import Callable
from typing import Any, Self


class SilentProgress:
    """tqdm-compatible sink for GUI executables without console streams."""

    def __init__(self, *_args: Any, **_kwargs: Any) -> None:
        self.total = _kwargs.get("total")
        self.n = int(_kwargs.get("initial", 0) or 0)
        self.disable = True
        self.format_dict: dict[str, object] = {"rate": None}

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def update(self, _amount: int = 1) -> None:
        self.n += _amount

    def close(self) -> None:
        pass

    def set_description(self, _description: str | None = None, **_kwargs: Any) -> None:
        pass

    def set_description_str(self, _description: str | None = None, **_kwargs: Any) -> None:
        pass

    def set_postfix(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    def set_postfix_str(self, _value: str | None = None, **_kwargs: Any) -> None:
        pass

    def refresh(self, *_args: Any, **_kwargs: Any) -> None:
        pass


def progress_class(callback: Callable[[float], None] | None) -> type[SilentProgress]:
    """Create a tqdm-compatible reporter without requiring a console stream."""
    if callback is None:
        return SilentProgress
    report = callback

    class CallbackProgress(SilentProgress):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._last_percent = -1
            self._emit()

        def update(self, amount: int = 1) -> None:
            super().update(amount)
            self._emit()

        def _emit(self) -> None:
            if self.total:
                value = min(1.0, self.n / self.total)
                percent = round(value * 100)
                if percent != self._last_percent:
                    self._last_percent = percent
                    report(value)

    return CallbackProgress
