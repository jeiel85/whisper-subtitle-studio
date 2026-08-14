from __future__ import annotations

import subprocess


def hidden_window_kwargs() -> dict[str, int]:
    """Prevent managed command-line tools from flashing a console in the GUI app."""
    flag = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return {"creationflags": flag} if flag else {}
