import pytest

from whisper_subtitle.translation.providers import (
    LocalLlamaTranslator,
    OpenAICompatibleTranslator,
    TranslationProviderError,
    TranslationRequest,
    _extract_json,
    validate_translations,
)


def test_extract_json_parses_plain_object() -> None:
    assert _extract_json('{"segments": [{"id": 1, "translation": "안녕"}]}') == {
        "segments": [{"id": 1, "translation": "안녕"}]
    }


def test_extract_json_strips_markdown_fence() -> None:
    content = '```json\n{"segments": [{"id": 1, "translation": "안녕"}]}\n```'
    assert _extract_json(content)["segments"][0]["translation"] == "안녕"


def test_extract_json_recovers_embedded_json_from_prose() -> None:
    content = 'Here is the result: {"segments": [{"id": 2, "translation": "반가워"}]}'
    assert _extract_json(content)["segments"][0]["id"] == 2


def test_extract_json_rejects_empty_content() -> None:
    with pytest.raises(TranslationProviderError, match="empty response"):
        _extract_json("  ")


def test_extract_json_rejects_invalid_json() -> None:
    with pytest.raises(TranslationProviderError):
        _extract_json("not json at all")


def test_local_llama_translator_uses_schema_and_disables_thinking() -> None:
    translator = LocalLlamaTranslator(8080)
    assert translator.response_format["type"] == "json_schema"
    assert translator.request_extra == {"enable_thinking": False}
    assert translator.base_url == "http://127.0.0.1:8080/v1"


def test_remote_translator_defaults_to_json_object_format() -> None:
    translator = OpenAICompatibleTranslator("https://example.test/v1", "key", "model")
    assert translator.response_format == {"type": "json_object"}


def test_validate_translations_rejects_empty_translation() -> None:
    request = TranslationRequest("en", "ko", [{"id": 1, "text": "hello"}])
    with pytest.raises(TranslationProviderError, match="empty translation"):
        validate_translations({"segments": [{"id": 1, "translation": "  "}]}, request)
