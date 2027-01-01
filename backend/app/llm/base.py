from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass


class LLMProviderError(Exception):
    """Base error for provider generation or health failures."""


class LLMTimeoutError(LLMProviderError):
    """Raised when a provider call exceeds its timeout."""


class LLMConfigError(LLMProviderError):
    """Raised when provider credentials or settings are missing or invalid."""


@dataclass(frozen=True)
class LLMResponseMeta:
    provider: str
    model: str
    finish_reason: str | None = None


class LLMProvider(ABC):
    """Async text generation interface used by Gemini and Ollama providers."""

    last_meta: LLMResponseMeta | None

    @abstractmethod
    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        """Return model text for the given system instruction and user prompt."""
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> bool:
        """Return True when the provider is reachable and configured."""
        raise NotImplementedError

    async def stream(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> AsyncIterator[str]:
        """Optional streaming helper. Default implementation yields one full reply."""
        text = await self.generate(
            system_prompt,
            user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        yield text
