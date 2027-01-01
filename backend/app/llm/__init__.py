from app.llm.base import (
    LLMConfigError,
    LLMProvider,
    LLMProviderError,
    LLMResponseMeta,
    LLMTimeoutError,
)
from app.llm.gemini_provider import GeminiProvider
from app.llm.ollama_provider import OllamaProvider
from app.llm.runtime_settings import (
    RuntimeProviderSettings,
    load_runtime_provider_settings,
)

__all__ = [
    "GeminiProvider",
    "LLMConfigError",
    "LLMProvider",
    "LLMProviderError",
    "LLMResponseMeta",
    "LLMTimeoutError",
    "OllamaProvider",
    "RuntimeProviderSettings",
    "get_llm_provider",
    "load_runtime_provider_settings",
]


async def get_llm_provider(
    provider_name: str | None = None,
    model_override: str | None = None,
    ollama_base_url_override: str | None = None,
) -> LLMProvider:
    """Build the active provider from Postgres app_settings, then config.py."""
    runtime = await load_runtime_provider_settings()
    selected = provider_name or runtime.active_provider
    if selected not in ("gemini", "ollama"):
        from app.llm.base import LLMConfigError

        raise LLMConfigError(f"Unknown LLM provider: {selected}")

    if selected == "gemini":
        return GeminiProvider(model=model_override or runtime.gemini_model)

    return OllamaProvider(
        base_url=ollama_base_url_override or runtime.ollama_base_url,
        model=model_override or runtime.ollama_model,
    )
