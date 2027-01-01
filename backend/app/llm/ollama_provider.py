import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.config import settings
from app.llm.base import (
    LLMConfigError,
    LLMProvider,
    LLMProviderError,
    LLMResponseMeta,
    LLMTimeoutError,
)

# Local 4B generation can take a while on CPU; keep connect short and read long.
DEFAULT_TIMEOUT = httpx.Timeout(connect=10.0, read=180.0, write=30.0, pool=10.0)
HEALTH_TIMEOUT = httpx.Timeout(connect=5.0, read=5.0, write=5.0, pool=5.0)


class OllamaProvider(LLMProvider):
    """Ollama chat provider. Base URL is overridable for LAN/Tailscale hosts."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: httpx.Timeout | float | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        if timeout is None:
            self.timeout = DEFAULT_TIMEOUT
        elif isinstance(timeout, httpx.Timeout):
            self.timeout = timeout
        else:
            self.timeout = httpx.Timeout(timeout)
        self._client = client
        self.last_meta: LLMResponseMeta | None = None

    def _resolve_model(self, model: str | None) -> str:
        resolved = model or self.model
        if not resolved:
            raise LLMConfigError("OLLAMA_MODEL is not set")
        return resolved

    def _resolve_base_url(self, base_url: str | None) -> str:
        resolved = (base_url or self.base_url).rstrip("/")
        if not resolved:
            raise LLMConfigError("OLLAMA_BASE_URL is not set")
        return resolved

    def _chat_payload(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        model: str,
        temperature: float,
        max_tokens: int,
        stream: bool,
    ) -> dict[str, Any]:
        return {
            "model": model,
            "stream": stream,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }

    def _client_or_new(self, timeout: httpx.Timeout) -> tuple[httpx.AsyncClient, bool]:
        if self._client is not None:
            return self._client, False
        return httpx.AsyncClient(timeout=timeout), True

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        model: str | None = None,
        base_url: str | None = None,
    ) -> str:
        resolved_model = self._resolve_model(model)
        resolved_base = self._resolve_base_url(base_url)
        client, owns_client = self._client_or_new(self.timeout)
        try:
            response = await client.post(
                f"{resolved_base}/api/chat",
                json=self._chat_payload(
                    system_prompt,
                    user_prompt,
                    model=resolved_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=False,
                ),
            )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama generate() timed out") from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Ollama generate() failed: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()

        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMProviderError(f"Unexpected Ollama response: {data!r}") from exc
        if not isinstance(content, str):
            raise LLMProviderError("Ollama response content was not text")

        self.last_meta = LLMResponseMeta(
            provider="ollama",
            model=resolved_model,
            finish_reason=str(data.get("done_reason")) if data.get("done_reason") else None,
        )
        return content

    async def stream(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        model: str | None = None,
        base_url: str | None = None,
    ) -> AsyncIterator[str]:
        resolved_model = self._resolve_model(model)
        resolved_base = self._resolve_base_url(base_url)
        client, owns_client = self._client_or_new(self.timeout)
        try:
            async with client.stream(
                "POST",
                f"{resolved_base}/api/chat",
                json=self._chat_payload(
                    system_prompt,
                    user_prompt,
                    model=resolved_model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    stream=True,
                ),
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        payload = json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise LLMProviderError(
                            f"Invalid Ollama stream chunk: {line!r}"
                        ) from exc
                    content = payload.get("message", {}).get("content")
                    if isinstance(content, str) and content:
                        yield content
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama stream() timed out") from exc
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Ollama stream() failed: {exc}") from exc
        finally:
            if owns_client:
                await client.aclose()

    async def health_check(self) -> bool:
        client, owns_client = self._client_or_new(HEALTH_TIMEOUT)
        try:
            response = await client.get(f"{self.base_url}/api/tags")
            return response.status_code == 200
        except httpx.HTTPError:
            return False
        finally:
            if owns_client:
                await client.aclose()
