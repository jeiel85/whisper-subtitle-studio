import httpx
import pytest

from whisper_subtitle.application.updates import UpdateCheckError, check_for_update


def test_update_check_reads_newer_release(monkeypatch: pytest.MonkeyPatch) -> None:
    response = httpx.Response(
        200, request=httpx.Request("GET", "https://api.github.com/releases/latest"),
        json={"tag_name": "v0.2.0", "html_url": "https://example.test/release", "body": "notes"},
    )
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: response)
    update = check_for_update("0.1.0")
    assert update.available
    assert update.release_url == "https://example.test/release"


def test_update_check_reports_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> httpx.Response:
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx, "get", fail)
    with pytest.raises(UpdateCheckError):
        check_for_update("0.1.0")
