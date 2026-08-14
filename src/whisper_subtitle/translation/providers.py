from __future__ import annotations

import asyncio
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


def validate_translations(payload: Any, request: TranslationRequest) -> dict[int, str]:
    """Validate a provider response while tolerating a meaningless singleton ID.

    Some local OpenAI-compatible models return a correct single translation but
    renumber its only ID.  With exactly one requested segment the association is
    unambiguous, so retain the translation and restore the application's ID.
    Multi-segment responses remain strict; the service can retry those safely as
    one-segment requests instead of guessing their correspondence.
    """
    items = payload["segments"]
    if not isinstance(items, list):
        raise TranslationProviderError("translation provider response has no segment list")

    result: dict[int, str] = {}
    for item in items:
        identifier = int(str(item["id"]))
        translation = str(item["translation"]).strip()
        if not translation:
            raise TranslationProviderError("translation provider returned an empty translation")
        if identifier in result:
            raise TranslationProviderError("provider returned duplicate segment IDs")
        result[identifier] = translation

    expected = [int(str(item["id"])) for item in request.segments]
    if len(expected) == 1 and len(result) == 1:
        return {expected[0]: next(iter(result.values()))}
    if set(result) != set(expected) or len(result) != len(expected):
        raise TranslationProviderError("provider changed segment IDs or count")
    return result


class OpenAICompatibleTranslator:
    """Opt-in text-only provider. The endpoint must return schema-constrained JSON."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 90.0,
        attempts: int = 3,
    ) -> None:
        if attempts < 1:
            raise TranslationProviderError("translation attempts must be positive")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.attempts = attempts

    async def translate(self, request: TranslationRequest) -> dict[int, str]:
        prompt = json.dumps(
            {
                "source_language": request.source_language,
                "target_language": request.target_language,
                "style": request.style,
                "segments": request.segments,
            },
            ensure_ascii=False,
        )
        system = (
            "Translate subtitle segments. Preserve every id. "
            f"Style instructions: {request.style}. "
            "Return only JSON: {segments:[{id,translation}]}"
        )
        try:
            response = await self._post_with_retry(
                {
                    "model": self.model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                }
            )
            content: str = response.json()["choices"][0]["message"]["content"]
            payload: Any = json.loads(content)
            return validate_translations(payload, request)
        except (httpx.HTTPError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise TranslationProviderError(f"translation provider response invalid: {exc}") from exc

    async def _post_with_retry(self, payload: dict[str, object]) -> httpx.Response:
        last_error: httpx.HTTPError | None = None
        for attempt in range(self.attempts):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.post(
                        f"{self.base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        json=payload,
                    )
                if response.status_code not in {429, 500, 502, 503, 504}:
                    response.raise_for_status()
                    return response
                last_error = httpx.HTTPStatusError("transient translation response", request=response.request, response=response)
            except httpx.TransportError as exc:
                last_error = exc
            if attempt < self.attempts - 1:
                await asyncio.sleep(2 ** attempt)
        if last_error:
            raise last_error
        raise TranslationProviderError("translation provider request failed")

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
            return validate_translations(payload, request)
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise TranslationProviderError(f"custom translation provider response invalid: {exc}") from exc
