import sys
from pathlib import Path

import pytest

from whisper_subtitle.config.settings import Settings
from whisper_subtitle.diagnostics.system import verify_database
from whisper_subtitle.security.secrets import SecretStoreError, WindowsSecretStore
from whisper_subtitle.util.logging import configure_logging


def test_settings_migrates_camel_case(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"schemaVersion": 1, "translation": {"targetLanguage":"ko", "outputSuffix":"kr"}}', encoding="utf-8")
    assert Settings.load(path).translation["target_language"] == "ko"


def test_settings_migrates_legacy_collision_choices_to_skip(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"schema_version": 1, "subtitle": {"overwrite_policy":"ask"}}', encoding="utf-8")
    assert Settings.load(path).subtitle["overwrite_policy"] == "skip"
    path.write_text('{"schema_version": 1, "subtitle": {"overwrite_policy":"rename"}}', encoding="utf-8")
    assert Settings.load(path).subtitle["overwrite_policy"] == "skip"


def test_settings_defaults_to_preserving_existing_subtitles() -> None:
    assert Settings().subtitle["overwrite_policy"] == "skip"


def test_settings_defaults_first_run_asset_preparation_to_pending(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text('{"schema_version": 1, "translation": {}}', encoding="utf-8")
    assert Settings.load(path).startup["transcription_assets_ready"] is False


def test_settings_accepts_utf8_bom_from_external_editor(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_bytes(b"\xef\xbb\xbf{\"schema_version\": 1, \"translation\": {}}")
    assert Settings.load(path).transcription["model"] == "base"


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only by product policy")
def test_settings_protects_translation_api_key(tmp_path: Path) -> None:
    settings = Settings()
    settings.set_translation_api_key("test-secret-value")
    assert settings.translation["api_key_protected"] != "test-secret-value"
    assert settings.translation_api_key() == "test-secret-value"
    path = tmp_path / "settings.json"
    settings.save(path)
    assert "test-secret-value" not in path.read_text(encoding="utf-8")


def test_dpapi_rejects_invalid_payload() -> None:
    with pytest.raises(SecretStoreError):
        WindowsSecretStore.unprotect("not base64!@")


def test_log_redacts_credentials(tmp_path: Path) -> None:
    path = tmp_path / "app.log"
    configure_logging(path).warning("Authorization: Bearer secret-token")
    assert "secret-token" not in path.read_text(encoding="utf-8")


def test_diagnostics_can_write_database(tmp_path: Path) -> None:
    assert verify_database(tmp_path / "diagnostics.sqlite3")
