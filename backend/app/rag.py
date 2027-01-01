"""RAG retrieval, scene prompt assembly, and Approve & Learn rule extraction."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.embeddings import embed_text, embed_texts
from app.llm.base import LLMProvider
from app.models import Chapter, SceneTag, SourceType, StyleChunk, StyleRule
from ingest.chunker import split_paragraphs

SCENE_SYSTEM_PROMPT = (
    "You write webnovel prose that matches the author's established voice. "
    "Follow the style rules, echo the retrieved passages without copying them, "
    "and continue cleanly from the continuity context. Write only the scene."
)
RULE_SYSTEM_PROMPT = (
    "You compare an AI draft with the author's edited final scene. "
    "Return 1 to 3 concise, actionable prose style rules. "
    "Ignore plot facts, names, and continuity. "
    "Write one rule per line and nothing else."
)
BULLET_RE = re.compile(r"^\s*(?:[-*]|\d+[.)])\s*")
SceneTagName = Literal["dialogue", "action", "lore", "general"]


@dataclass(frozen=True)
class RetrievedChunk:
    id: uuid.UUID
    novel_id: uuid.UUID
    chapter_id: uuid.UUID | None
    source_type: str
    scene_tag: str
    content: str
    weight: float
    distance: float


@dataclass(frozen=True)
class ScenePrompt:
    system_prompt: str
    user_prompt: str
    retrieved_chunk_ids: list[uuid.UUID]


def rank_retrieved_chunks(
    chunks: list[RetrievedChunk],
    top_k: int,
) -> list[RetrievedChunk]:
    """Prefer canon over reference, then closer weighted cosine distance."""
    ranked = sorted(
        chunks,
        key=lambda chunk: (
            0 if chunk.source_type == SourceType.CANON.value else 1,
            chunk.distance / max(chunk.weight, 0.01),
        ),
    )
    return ranked[:top_k]


def continuity_tail(text: str | None, *, paragraphs: int = 2) -> str:
    if not text:
        return ""
    parts = split_paragraphs(text)
    if not parts:
        return text.strip()
    return "\n\n".join(parts[-paragraphs:])


def parse_style_rules(raw: str, *, limit: int = 3) -> list[str]:
    rules: list[str] = []
    for line in raw.splitlines():
        cleaned = BULLET_RE.sub("", line).strip().strip('"')
        if not cleaned:
            continue
        if cleaned.lower().startswith(("here are", "rules:", "style rules")):
            continue
        rules.append(cleaned)
        if len(rules) >= limit:
            break
    return rules


async def retrieve_style_chunks(
    session: AsyncSession,
    query_embedding: list[float],
    *,
    novel_id: uuid.UUID | None = None,
    scene_tag: str | None = None,
    top_k: int = 6,
) -> list[RetrievedChunk]:
    distance = StyleChunk.embedding.cosine_distance(query_embedding)
    stmt = (
        select(StyleChunk, distance.label("distance"))
        .where(StyleChunk.embedding.is_not(None))
        .order_by(
            case((StyleChunk.source_type == SourceType.CANON.value, 0), else_=1),
            distance / StyleChunk.weight,
        )
        .limit(max(top_k * 3, top_k))
    )
    if novel_id is not None:
        stmt = stmt.where(StyleChunk.novel_id == novel_id)
    if scene_tag is not None:
        stmt = stmt.where(StyleChunk.scene_tag == scene_tag)

    result = await session.execute(stmt)
    retrieved: list[RetrievedChunk] = []
    for chunk, dist in result.all():
        retrieved.append(
            RetrievedChunk(
                id=chunk.id,
                novel_id=chunk.novel_id,
                chapter_id=chunk.chapter_id,
                source_type=chunk.source_type,
                scene_tag=chunk.scene_tag,
                content=chunk.content,
                weight=float(chunk.weight),
                distance=float(dist if dist is not None else 1.0),
            )
        )
    return rank_retrieved_chunks(retrieved, top_k)


async def load_active_style_rules(
    session: AsyncSession,
    novel_id: uuid.UUID,
    *,
    limit: int | None = None,
) -> list[StyleRule]:
    cap = limit if limit is not None else settings.max_style_rules
    result = await session.execute(
        select(StyleRule)
        .where(StyleRule.novel_id == novel_id, StyleRule.active.is_(True))
        .order_by(StyleRule.created_at.desc())
        .limit(cap)
    )
    return list(result.scalars().all())


async def load_continuity_context(
    session: AsyncSession,
    novel_id: uuid.UUID,
    *,
    chapter_id: uuid.UUID | None = None,
    notes: str | None = None,
) -> str:
    current_index: int | None = None
    if chapter_id is not None:
        current = await session.get(Chapter, chapter_id)
        if current is not None:
            current_index = current.chapter_index

    stmt = select(Chapter).where(Chapter.novel_id == novel_id)
    if current_index is not None:
        stmt = stmt.where(Chapter.chapter_index < current_index)
    stmt = stmt.order_by(Chapter.chapter_index.desc()).limit(1)
    previous = (await session.execute(stmt)).scalar_one_or_none()

    sections: list[str] = []
    if previous is not None:
        source = previous.raw_text or previous.raw_draft
        tail = continuity_tail(source)
        if tail:
            sections.append(tail)
    if notes:
        sections.append(notes.strip())
    return "\n\n".join(sections)


def build_scene_prompt(
    *,
    bullet_points: list[str],
    style_rules: list[str],
    chunks: list[RetrievedChunk],
    continuity: str,
    scene_tag: str | None = None,
) -> ScenePrompt:
    rule_block = "\n".join(f"- {rule}" for rule in style_rules) or "- Match the retrieved passages."
    passage_block = "\n\n".join(
        f"[{chunk.source_type}/{chunk.scene_tag}] {chunk.content}" for chunk in chunks
    ) or "(no retrieved passages)"
    bullets = "\n".join(f"- {point}" for point in bullet_points)
    tag_line = f"Scene tag: {scene_tag}\n" if scene_tag else ""
    continuity_block = continuity.strip() or "(none)"
    user_prompt = (
        f"{tag_line}"
        "Style rules:\n"
        f"{rule_block}\n\n"
        "Retrieved passages:\n"
        f"{passage_block}\n\n"
        "Continuity:\n"
        f"{continuity_block}\n\n"
        "Write the scene from these beats:\n"
        f"{bullets}"
    )
    return ScenePrompt(
        system_prompt=SCENE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        retrieved_chunk_ids=[chunk.id for chunk in chunks],
    )


async def assemble_scene_prompt(
    session: AsyncSession,
    *,
    novel_id: uuid.UUID,
    bullet_points: list[str],
    chapter_id: uuid.UUID | None = None,
    scene_tag: str | None = None,
    notes: str | None = None,
    top_k: int | None = None,
) -> ScenePrompt:
    query = "\n".join(bullet_points)
    if scene_tag:
        query = f"{scene_tag}\n{query}"
    embedding = await embed_text(query)
    chunks = await retrieve_style_chunks(
        session,
        embedding,
        novel_id=novel_id,
        scene_tag=scene_tag,
        top_k=top_k or settings.rag_top_k,
    )
    rules = await load_active_style_rules(session, novel_id)
    continuity = await load_continuity_context(
        session,
        novel_id,
        chapter_id=chapter_id,
        notes=notes,
    )
    return build_scene_prompt(
        bullet_points=bullet_points,
        style_rules=[rule.rule_text for rule in rules],
        chunks=chunks,
        continuity=continuity,
        scene_tag=scene_tag,
    )


async def extract_style_rules(
    raw_draft: str,
    approved_text: str,
    llm: LLMProvider,
) -> list[str]:
    user_prompt = (
        "AI raw draft:\n"
        f"{raw_draft}\n\n"
        "Author approved text:\n"
        f"{approved_text}\n\n"
        "Extract 1-3 prose style rules that capture how the approved text differs."
    )
    raw = await llm.generate(
        RULE_SYSTEM_PROMPT,
        user_prompt,
        temperature=0.2,
        max_tokens=512,
    )
    return parse_style_rules(raw)


async def embed_canon_chunks(texts: list[str]) -> list[list[float]]:
    return await embed_texts(texts)


def validate_scene_tag(scene_tag: str | None) -> str | None:
    if scene_tag is None:
        return None
    allowed = {tag.value for tag in SceneTag}
    if scene_tag not in allowed:
        raise ValueError(f"scene_tag must be one of {sorted(allowed)}")
    return scene_tag
