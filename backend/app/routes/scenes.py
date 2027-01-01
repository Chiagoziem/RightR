import uuid
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.db import SessionLocal
from app.llm import LLMConfigError, LLMProviderError, get_llm_provider
from app.models import Chapter, ChapterStatus, Novel
from app.rag import assemble_scene_prompt, validate_scene_tag

router = APIRouter(prefix="/scenes", tags=["scenes"])


class SceneGenerateRequest(BaseModel):
    novel_id: uuid.UUID
    chapter_id: uuid.UUID | None = None
    bullet_points: list[str] = Field(min_length=1)
    scene_tag: Literal["dialogue", "action", "lore", "general"] | None = None
    provider_override: Literal["gemini", "ollama"] | None = None
    model_override: str | None = None
    top_k: int = Field(default=6, ge=1, le=24)
    notes: str | None = None


class SceneGenerateResponse(BaseModel):
    chapter_id: uuid.UUID
    raw_draft: str
    provider_used: str
    retrieved_chunk_ids: list[uuid.UUID]


@router.post("/generate", response_model=SceneGenerateResponse)
async def generate_scene(payload: SceneGenerateRequest) -> SceneGenerateResponse:
    try:
        validate_scene_tag(payload.scene_tag)
        llm = await get_llm_provider(
            provider_name=payload.provider_override,
            model_override=payload.model_override,
        )
    except (ValueError, LLMConfigError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    async with SessionLocal() as session:
        novel = await session.get(Novel, payload.novel_id)
        if novel is None:
            raise HTTPException(status_code=404, detail="Novel not found")

        chapter: Chapter | None = None
        if payload.chapter_id is not None:
            chapter = await session.get(Chapter, payload.chapter_id)
            if chapter is None or chapter.novel_id != payload.novel_id:
                raise HTTPException(status_code=404, detail="Chapter not found")

        prompt = await assemble_scene_prompt(
            session,
            novel_id=payload.novel_id,
            bullet_points=payload.bullet_points,
            chapter_id=payload.chapter_id,
            scene_tag=payload.scene_tag,
            notes=payload.notes,
            top_k=payload.top_k,
        )
        try:
            raw_draft = await llm.generate(prompt.system_prompt, prompt.user_prompt)
        except LLMProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        if chapter is None:
            max_index = await session.scalar(
                select(func.max(Chapter.chapter_index)).where(
                    Chapter.novel_id == payload.novel_id
                )
            )
            chapter = Chapter(
                id=uuid.uuid4(),
                novel_id=payload.novel_id,
                chapter_index=(max_index or 0) + 1,
                title=None,
                raw_text=raw_draft,
                raw_draft=raw_draft,
                status=ChapterStatus.DRAFT.value,
            )
            session.add(chapter)
        else:
            chapter.raw_text = raw_draft
            chapter.raw_draft = raw_draft
            chapter.status = ChapterStatus.DRAFT.value

        await session.commit()
        provider_used = payload.provider_override
        if provider_used is None and llm.last_meta is not None:
            provider_used = llm.last_meta.provider
        if provider_used is None:
            provider_used = type(llm).__name__.replace("Provider", "").lower()

        return SceneGenerateResponse(
            chapter_id=chapter.id,
            raw_draft=raw_draft,
            provider_used=provider_used,
            retrieved_chunk_ids=prompt.retrieved_chunk_ids,
        )
