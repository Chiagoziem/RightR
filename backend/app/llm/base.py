from abc import ABC, abstractmethod


class LLMProvider(ABC):
    """Async text generation interface used by Gemini and Ollama providers."""

    @abstractmethod
    async def generate(self, system: str, prompt: str) -> str:
        """Return model text for the given system instruction and user prompt."""
        raise NotImplementedError
