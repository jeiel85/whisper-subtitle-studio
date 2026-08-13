from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx


@dataclass(frozen=True)
class TranslationRequest:
    source_language: str
    target_language: str
    segments: list[dict[str, object]]
    style: str = "natural"


class TranslationProviderError(RuntimeError):
    pass


class TranslationProvider(Protocol):
    async def translate(self, request: TranslationRequest) -> dict[int, str]: ...


class OpenAICompatibleTranslator:
    """Opt-in text-only provider. The endpoint must return schema-constrained JSON."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float = 90.0) -> None:
        self.base_url, self.api_key, self.model, self.timeout = base_url.rstrip("/"), api_key, model, timeout

    async def translate(self, request: TranslationRequest) -> dict[int, str]:
        prompt = json.dumps({"source_language": request.source_language, "target_language": request.target_language,
                             "style": request.style, "segments": request.segments}, ensure_ascii=False)
        system = "Translate subtitle segments. Preserve every id. Return only JSON: {segments:[{id,translation}]}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(f"{self.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={"model": self.model, "temperature": 0, "response_format": {"type": "json_object"},
                          "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
                response.raise_for_status()
            content: str = response.json()["choices"][0]["message"]["content"]
            payload: Any = json.loads(content)
            result = {int(str(item["id"])): str(item["translation"]) for item in payload["segments"]}
            expected = {int(str(item["id"])) for item in request.segments}
            if set(result) != expected:
                raise TranslationProviderError("provider changed segment IDs or count")
            return result
        except (httpx.HTTPError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise TranslationProviderError(f"translation provider response invalid: {exc}") from exc

    async def health_check(self) -> None:
        """Verify credentials and endpoint without sending user subtitle text."""
        try:
            async with httpx.AsyncClient(timeout=min(self.timeout, 20.0)) as client:
                response = await client.get(
                    f"{self.base_url}/models", headers={"Authorization": f"Bearer {self.api_key}"}
                )
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise TranslationProviderError(f"translation provider is unavailable: {exc}") from exc


class LocalLlamaTranslator(OpenAICompatibleTranslator):
    """llama-server's OpenAI-compatible loopback endpoint."""

    def __init__(self, port: int, model: str = "local-model", timeout: float = 180.0) -> None:
        if not 1 <= port <= 65535:
            raise TranslationProviderError("invalid llama-server port")
        super().__init__(f"http://127.0.0.1:{port}/v1", "local-runtime", model, timeout)


class CustomHttpTranslator:
    """Generic JSON-over-HTTP translation adapter with strict segment validation."""

    def __init__(self, url: str, headers: dict[str, str] | None = None, timeout: float = 90.0) -> None:
        self.url, self.headers, self.timeout = url, headers or {}, timeout

    async def translate(self, request: TranslationRequest) -> dict[int, str]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(self.url, headers=self.headers, json={"source_language": request.source_language, "target_language": request.target_language, "style": request.style, "segments": request.segments})
                response.raise_for_status()
            payload: Any = response.json()
            result = {int(str(item["id"])): str(item["translation"]) for item in payload["segments"]}
            if set(result) != {int(str(item["id"])) for item in request.segments}:
                raise TranslationProviderError("provider changed segment IDs or count")
            return result
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise TranslationProviderError(f"custom translation provider response invalid: {exc}") from exc
