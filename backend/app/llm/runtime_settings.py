from dataclasses import dataclass
from typing import Literal

from app.config import settings
from app.db import SessionLocal
from app.models import AppSettings

ProviderName = Literal["gemini", "ollama"]
SettingsSource = Literal["database", "config"]


@dataclass(frozen=True)
class RuntimeProviderSettings:
    active_provider: ProviderName
    gemini_model: str
    ollama_model: str
    ollama_base_url: str
    source: SettingsSource


def config_provider_settings() -> RuntimeProviderSettings:
    return RuntimeProviderSettings(
        active_provider=settings.active_provider,
        gemini_model=settings.gemini_model,
        ollama_model=settings.ollama_model,
        ollama_base_url=settings.ollama_base_url,
        source="config",
    )


def _as_provider_name(value: str | None, fallback: ProviderName) -> ProviderName:
    if value == "gemini" or value == "ollama":
        return value
    return fallback


async def load_runtime_provider_settings() -> RuntimeProviderSettings:
    fallback = config_provider_settings()
    try:
        async with SessionLocal() as session:
            row = await session.get(AppSettings, 1)
    except Exception:
        return fallback

    if row is None:
        return fallback

    return RuntimeProviderSettings(
        active_provider=_as_provider_name(row.active_provider, fallback.active_provider),
        gemini_model=row.gemini_model or fallback.gemini_model,
        ollama_model=row.ollama_model or fallback.ollama_model,
        ollama_base_url=row.ollama_base_url or fallback.ollama_base_url,
        source="database",
    )


async def update_runtime_provider_settings(
    *,
    active_provider: ProviderName | None = None,
    gemini_model: str | None = None,
    ollama_model: str | None = None,
    ollama_base_url: str | None = None,
) -> RuntimeProviderSettings:
    current = await load_runtime_provider_settings()
    next_provider = active_provider or current.active_provider
    next_gemini_model = gemini_model or current.gemini_model
    next_ollama_model = ollama_model or current.ollama_model
    next_ollama_base_url = ollama_base_url or current.ollama_base_url

    async with SessionLocal() as session:
        row = await session.get(AppSettings, 1)
        if row is None:
            row = AppSettings(id=1)
            session.add(row)
        row.active_provider = next_provider
        row.gemini_model = next_gemini_model
        row.ollama_model = next_ollama_model
        row.ollama_base_url = next_ollama_base_url
        await session.commit()

    return RuntimeProviderSettings(
        active_provider=next_provider,
        gemini_model=next_gemini_model,
        ollama_model=next_ollama_model,
        ollama_base_url=next_ollama_base_url,
        source="database",
    )
