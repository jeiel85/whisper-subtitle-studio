from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class CatalogError(ValueError):
    pass


def load_catalog(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload if isinstance(payload, list) else list(payload.values())
    for entry in entries:
        if not entry.get("id") or not entry.get("license"):
            raise CatalogError(f"catalog entry missing id/license: {entry}")
        if not entry.get("revision"):
            raise CatalogError(f"catalog entry missing pinned revision: {entry['id']}")
    return entries
