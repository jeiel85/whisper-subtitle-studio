from __future__ import annotations

from dataclasses import dataclass

import httpx
from packaging.version import Version


@dataclass(frozen=True)
class UpdateInfo:
    current: str
    latest: str | None
    release_url: str | None
    notes: str = ""

    @property
    def available(self) -> bool:
        return self.latest is not None and Version(self.latest) > Version(self.current)


class UpdateCheckError(RuntimeError):
    pass


def check_for_update(current: str, repository: str = "jeiel85/whisper-subtitle-studio") -> UpdateInfo:
    """Fetch public release metadata only; no local user data is transmitted."""
    try:
        response = httpx.get(
            f"https://api.github.com/repos/{repository}/releases/latest",
            headers={"Accept": "application/vnd.github+json", "User-Agent": "WhisperSubtitleStudio"},
            timeout=10.0,
        )
        if response.status_code == 404:
            return UpdateInfo(current, None, None)
        response.raise_for_status()
        payload = response.json()
        latest = str(payload["tag_name"]).removeprefix("v")
        return UpdateInfo(current, latest, str(payload["html_url"]), str(payload.get("body") or ""))
    except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
        raise UpdateCheckError(f"could not check for updates: {exc}") from exc
