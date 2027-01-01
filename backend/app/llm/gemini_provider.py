from collections.abc import AsyncIterator
from typing import Any

from app.config import settings
from app.llm.base import (
    LLMConfigError,
    LLMProvider,
    LLMProviderError,
    LLMResponseMeta,
    LLMTimeoutError,
)

DEFAULT_TIMEOUT_SECONDS = 60.0


class GeminiProvider(LLMProvider):
    """Gemini Developer API provider using the official google-genai SDK."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        client: Any | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.gemini_api_key
        self.model = model or settings.gemini_model
        self.timeout = timeout
        self._client = client
        self.last_meta: LLMResponseMeta | None = None

    def _require_client(self) -> Any:
        if not self.api_key and self._client is None:
            raise LLMConfigError("GEMINI_API_KEY is not set")
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def _config(
        self,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> Any:
        from google.genai import types

        return types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            max_output_tokens=max_tokens,
        )

    def _resolve_model(self, model: str | None) -> str:
        resolved = model or self.model
        if not resolved:
            raise LLMConfigError("GEMINI_MODEL is not set")
        return resolved

    def _extract_text(self, response: Any) -> str:
        text = getattr(response, "text", None)
        if isinstance(text, str) and text:
            return text
        raise LLMProviderError("Gemini response did not include text")

    def _store_meta(self, model: str, response: Any) -> None:
        finish_reason: str | None = None
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            reason = getattr(candidates[0], "finish_reason", None)
            finish_reason = str(reason) if reason is not None else None
        self.last_meta = LLMResponseMeta(
            provider="gemini",
            model=model,
            finish_reason=finish_reason,
        )

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        model: str | None = None,
    ) -> str:
        import asyncio

        resolved_model = self._resolve_model(model)
        client = self._require_client()
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=resolved_model,
                    contents=user_prompt,
                    config=self._config(system_prompt, temperature, max_tokens),
                ),
                timeout=self.timeout,
            )
        except TimeoutError as exc:
            raise LLMTimeoutError("Gemini generate() timed out") from exc
        except LLMProviderError:
            raise
        except Exception as exc:
            raise LLMProviderError(f"Gemini generate() failed: {exc}") from exc

        self._store_meta(resolved_model, response)
        return self._extract_text(response)

    async def stream(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 2048,
        model: str | None = None,
    ) -> AsyncIterator[str]:
        resolved_model = self._resolve_model(model)
        client = self._require_client()
        try:
            stream = await client.aio.models.generate_content_stream(
                model=resolved_model,
                contents=user_prompt,
                config=self._config(system_prompt, temperature, max_tokens),
            )
            async for chunk in stream:
                text = getattr(chunk, "text", None)
                if isinstance(text, str) and text:
                    yield text
        except TimeoutError as exc:
            raise LLMTimeoutError("Gemini stream() timed out") from exc
        except LLMProviderError:
            raise
        except Exception as exc:
            raise LLMProviderError(f"Gemini stream() failed: {exc}") from exc

    async def health_check(self) -> bool:
        if not self.api_key and self._client is None:
            return False
        try:
            client = self._require_client()
            await client.aio.models.get(model=self._resolve_model(None))
        except Exception:
            return False
        return True
