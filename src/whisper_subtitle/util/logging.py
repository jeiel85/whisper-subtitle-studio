from __future__ import annotations

import logging
import re
from pathlib import Path


class SensitiveTextFilter(logging.Filter):
    patterns = (re.compile(r"Bearer\s+\S+", re.IGNORECASE), re.compile(r"(api[_-]?key\s*[=:]\s*)\S+", re.IGNORECASE))

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        for pattern in self.patterns:
            message = pattern.sub(r"\1[REDACTED]" if pattern.groups else "Bearer [REDACTED]", message)
        record.msg, record.args = message, ()
        return True


def configure_logging(path: Path, debug: bool = False) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("whisper_subtitle")
    logger.handlers.clear()
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.addFilter(SensitiveTextFilter())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    logger.propagate = False
    return logger
