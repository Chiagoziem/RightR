import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Chapter, Novel, StyleRule

router = APIRouter(tags=["library"])


class NovelOut(BaseModel):
    id: uuid.UUID
    title: str
    source_url: str | None
    adapter_key: str | None
    is_canon: bool
    chapter_count: int
    created_at: datetime


class ChapterOut(BaseModel):
    id: uuid.UUID
    novel_id: uuid.UUID
    chapter_index: int
    title: str | None
    raw_text: str | None
    raw_draft: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class StyleRuleOut(BaseModel):
    id: uuid.UUID
    novel_id: uuid.UUID
    rule_text: str
    active: bool
    source_chapter_id: uuid.UUID | None
    created_at: datetime


def _chapter_out(chapter: Chapter) -> ChapterOut:
    return ChapterOut(
        id=chapter.id,
        novel_id=chapter.novel_id,
        chapter_index=chapter.chapter_index,
        title=chapter.title,
        raw_text=chapter.raw_text,
        raw_draft=chapter.raw_draft,
        status=chapter.status,
        created_at=chapter.created_at,
        updated_at=chapter.updated_at,
    )


@router.get("/novels", response_model=list[NovelOut])
async def list_novels() -> list[NovelOut]:
    async with SessionLocal() as session:
        chapter_counts = (
            select(Chapter.novel_id, func.count(Chapter.id).label("chapter_count"))
            .group_by(Chapter.novel_id)
            .subquery()
        )
        result = await session.execute(
            select(Novel, func.coalesce(chapter_counts.c.chapter_count, 0))
            .outerjoin(chapter_counts, chapter_counts.c.novel_id == Novel.id)
            .order_by(Novel.created_at.desc())
        )
        return [
            NovelOut(
                id=novel.id,
                title=novel.title,
                source_url=novel.source_url,
                adapter_key=novel.adapter_key,
                is_canon=novel.is_canon,
                chapter_count=int(count or 0),
                created_at=novel.created_at,
            )
            for novel, count in result.all()
        ]


@router.get("/novels/{novel_id}", response_model=NovelOut)
async def get_novel(novel_id: uuid.UUID) -> NovelOut:
    novels = await list_novels()
    for novel in novels:
        if novel.id == novel_id:
            return novel
    raise HTTPException(status_code=404, detail="Novel not found")


@router.get("/novels/{novel_id}/chapters", response_model=list[ChapterOut])
async def list_chapters(novel_id: uuid.UUID) -> list[ChapterOut]:
    async with SessionLocal() as session:
        novel = await session.get(Novel, novel_id)
        if novel is None:
            raise HTTPException(status_code=404, detail="Novel not found")
        result = await session.execute(
            select(Chapter)
            .where(Chapter.novel_id == novel_id)
            .order_by(Chapter.chapter_index.asc())
        )
        return [_chapter_out(chapter) for chapter in result.scalars().all()]


@router.get("/chapters/{chapter_id}", response_model=ChapterOut)
async def get_chapter(chapter_id: uuid.UUID) -> ChapterOut:
    async with SessionLocal() as session:
        chapter = await session.get(Chapter, chapter_id)
        if chapter is None:
            raise HTTPException(status_code=404, detail="Chapter not found")
        return _chapter_out(chapter)


@router.get("/novels/{novel_id}/style-rules", response_model=list[StyleRuleOut])
async def list_style_rules(novel_id: uuid.UUID) -> list[StyleRuleOut]:
    async with SessionLocal() as session:
        novel = await session.get(Novel, novel_id)
        if novel is None:
            raise HTTPException(status_code=404, detail="Novel not found")
        result = await session.execute(
            select(StyleRule)
            .where(StyleRule.novel_id == novel_id)
            .order_by(StyleRule.created_at.desc())
        )
        return [
            StyleRuleOut(
                id=rule.id,
                novel_id=rule.novel_id,
                rule_text=rule.rule_text,
                active=rule.active,
                source_chapter_id=rule.source_chapter_id,
                created_at=rule.created_at,
            )
            for rule in result.scalars().all()
        ]
