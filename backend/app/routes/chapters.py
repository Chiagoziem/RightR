import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from app.db import SessionLocal
from app.llm import LLMProviderError, get_llm_provider
from app.models import Chapter, ChapterStatus, SourceType, StyleChunk, StyleRule
from app.rag import embed_canon_chunks, extract_style_rules
from ingest.chunker import chunk_text

router = APIRouter(tags=["chapters"])


class ApproveChapterRequest(BaseModel):
    final_text: str = Field(min_length=1)
    title: str | None = None
    extract_rules: bool = True


class StyleRuleOut(BaseModel):
    id: uuid.UUID
    rule_text: str
    active: bool


class ApproveChapterResponse(BaseModel):
    chapter_id: uuid.UUID
    status: str
    canon_chunks: int
    new_rules: list[StyleRuleOut]


class PruneStyleRulesRequest(BaseModel):
    novel_id: uuid.UUID
    deactivate_ids: list[uuid.UUID] = Field(default_factory=list)
    delete_ids: list[uuid.UUID] = Field(default_factory=list)
    consolidate: bool = False
    keep_active: int = Field(default=25, ge=1, le=100)


class PruneStyleRulesResponse(BaseModel):
    deactivated: int
    deleted: int
    remaining_active: int


async def _replace_canon_chunks(
    session,
    chapter: Chapter,
    final_text: str,
) -> int:
    await session.execute(
        delete(StyleChunk).where(
            StyleChunk.chapter_id == chapter.id,
            StyleChunk.source_type == SourceType.CANON.value,
        )
    )
    pieces = chunk_text(final_text)
    if not pieces:
        return 0
    vectors = await embed_canon_chunks([piece.content for piece in pieces])
    if len(vectors) != len(pieces):
        raise RuntimeError("Embedding count did not match canon chunk count")
    for piece, vector in zip(pieces, vectors, strict=True):
        session.add(
            StyleChunk(
                id=uuid.uuid4(),
                novel_id=chapter.novel_id,
                chapter_id=chapter.id,
                source_type=SourceType.CANON.value,
                scene_tag=piece.scene_tag,
                content=piece.content,
                embedding=vector,
                weight=1.5,
            )
        )
    await session.flush()
    return len(pieces)


@router.post("/chapters/{chapter_id}/approve", response_model=ApproveChapterResponse)
async def approve_chapter(
    chapter_id: uuid.UUID,
    payload: ApproveChapterRequest,
) -> ApproveChapterResponse:
    async with SessionLocal() as session:
        chapter = await session.get(Chapter, chapter_id)
        if chapter is None:
            raise HTTPException(status_code=404, detail="Chapter not found")

        raw_draft = chapter.raw_draft or (
            chapter.raw_text if chapter.status == ChapterStatus.DRAFT.value else None
        )
        chapter.raw_text = payload.final_text
        if payload.title is not None:
            chapter.title = payload.title
        chapter.status = ChapterStatus.APPROVED.value
        chapter.updated_at = datetime.now(timezone.utc)

        try:
            canon_chunks = await _replace_canon_chunks(session, chapter, payload.final_text)
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Failed to store canon chunks: {exc}",
            ) from exc

        new_rules: list[StyleRule] = []
        if payload.extract_rules and raw_draft:
            try:
                llm = await get_llm_provider()
                extracted = await extract_style_rules(raw_draft, payload.final_text, llm)
            except LLMProviderError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
            for rule_text in extracted:
                rule = StyleRule(
                    id=uuid.uuid4(),
                    novel_id=chapter.novel_id,
                    rule_text=rule_text,
                    source_chapter_id=chapter.id,
                    active=True,
                )
                session.add(rule)
                new_rules.append(rule)

        await session.commit()
        return ApproveChapterResponse(
            chapter_id=chapter.id,
            status=chapter.status,
            canon_chunks=canon_chunks,
            new_rules=[
                StyleRuleOut(id=rule.id, rule_text=rule.rule_text, active=rule.active)
                for rule in new_rules
            ],
        )


@router.post("/style-rules/prune", response_model=PruneStyleRulesResponse)
async def prune_style_rules(payload: PruneStyleRulesRequest) -> PruneStyleRulesResponse:
    async with SessionLocal() as session:
        deactivated = 0
        deleted = 0

        if payload.delete_ids:
            result = await session.execute(
                select(StyleRule).where(
                    StyleRule.novel_id == payload.novel_id,
                    StyleRule.id.in_(payload.delete_ids),
                )
            )
            for rule in result.scalars().all():
                await session.delete(rule)
                deleted += 1

        if payload.deactivate_ids:
            result = await session.execute(
                select(StyleRule).where(
                    StyleRule.novel_id == payload.novel_id,
                    StyleRule.id.in_(payload.deactivate_ids),
                )
            )
            for rule in result.scalars().all():
                if rule.active:
                    rule.active = False
                    deactivated += 1

        if payload.consolidate:
            result = await session.execute(
                select(StyleRule)
                .where(
                    StyleRule.novel_id == payload.novel_id,
                    StyleRule.active.is_(True),
                )
                .order_by(StyleRule.created_at.desc())
            )
            active_rules = list(result.scalars().all())
            for rule in active_rules[payload.keep_active :]:
                rule.active = False
                deactivated += 1

        remaining_count = int(
            await session.scalar(
                select(func.count())
                .select_from(StyleRule)
                .where(
                    StyleRule.novel_id == payload.novel_id,
                    StyleRule.active.is_(True),
                )
            )
            or 0
        )
        await session.commit()
        return PruneStyleRulesResponse(
            deactivated=deactivated,
            deleted=deleted,
            remaining_active=remaining_count,
        )


@router.delete("/style-rules/{rule_id}", response_model=StyleRuleOut)
async def delete_style_rule(rule_id: uuid.UUID) -> StyleRuleOut:
    async with SessionLocal() as session:
        rule = await session.get(StyleRule, rule_id)
        if rule is None:
            raise HTTPException(status_code=404, detail="Style rule not found")
        rule.active = False
        await session.commit()
        return StyleRuleOut(id=rule.id, rule_text=rule.rule_text, active=rule.active)
