from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, HttpUrl

from app.config import settings
from app.llm.runtime_settings import (
    RuntimeProviderSettings,
    load_runtime_provider_settings,
    update_runtime_provider_settings,
)

router = APIRouter(prefix="/settings", tags=["settings"])


class ProviderSettingsResponse(BaseModel):
    active_provider: Literal["gemini", "ollama"]
    gemini_model: str
    ollama_model: str
    ollama_base_url: str
    source: Literal["database", "config"]
    has_gemini_key: bool


class ProviderSettingsPatch(BaseModel):
    active_provider: Literal["gemini", "ollama"] | None = None
    gemini_model: str | None = Field(default=None, min_length=1)
    ollama_model: str | None = Field(default=None, min_length=1)
    ollama_base_url: str | None = Field(default=None, min_length=1)


def _to_response(runtime: RuntimeProviderSettings) -> ProviderSettingsResponse:
    return ProviderSettingsResponse(
        active_provider=runtime.active_provider,
        gemini_model=runtime.gemini_model,
        ollama_model=runtime.ollama_model,
        ollama_base_url=runtime.ollama_base_url,
        source=runtime.source,
        has_gemini_key=bool(settings.gemini_api_key),
    )


@router.get("/provider", response_model=ProviderSettingsResponse)
async def get_provider_settings() -> ProviderSettingsResponse:
    return _to_response(await load_runtime_provider_settings())


@router.patch("/provider", response_model=ProviderSettingsResponse)
async def patch_provider_settings(
    payload: ProviderSettingsPatch,
) -> ProviderSettingsResponse:
    if payload.ollama_base_url is not None:
        try:
            HttpUrl(payload.ollama_base_url)
        except Exception as exc:
            raise HTTPException(
                status_code=422,
                detail="ollama_base_url must be a valid URL",
            ) from exc

    if (
        payload.active_provider is None
        and payload.gemini_model is None
        and payload.ollama_model is None
        and payload.ollama_base_url is None
    ):
        raise HTTPException(status_code=422, detail="No settings fields provided")

    try:
        updated = await update_runtime_provider_settings(
            active_provider=payload.active_provider,
            gemini_model=payload.gemini_model,
            ollama_model=payload.ollama_model,
            ollama_base_url=payload.ollama_base_url,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Unable to persist provider settings: {exc}",
        ) from exc
    return _to_response(updated)
