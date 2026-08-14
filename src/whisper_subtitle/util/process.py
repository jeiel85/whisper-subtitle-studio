from __future__ import annotations

import subprocess


def hidden_window_creationflags() -> int:
    """Prevent managed command-line tools from flashing a console in the GUI app."""
    return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
