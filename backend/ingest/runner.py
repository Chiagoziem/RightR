"""CLI and reusable ingestion runner for local personal-reference novels."""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import SessionLocal
from app.embeddings import embed_texts
from app.models import Chapter, ChapterStatus, Novel, SourceType, StyleChunk
from ingest.adapters.base import SiteAdapter
from ingest.adapters.example_site import ExampleSiteAdapter
from ingest.chunker import TextChunk, chunk_text

ADAPTERS: dict[str, type[SiteAdapter]] = {
    ExampleSiteAdapter.adapter_key: ExampleSiteAdapter,
}

SITES_PATH = Path(__file__).with_name("sites.json")

EmbedFn = Callable[[list[str]], Awaitable[list[list[float]]]]


@dataclass(frozen=True)
class IngestResult:
    novel_id: str
    adapter_key: str
    chapters_ingested: int
    chunks_inserted: int
    chunks_skipped: int


class IngestStore(Protocol):
    async def upsert_novel(
        self,
        *,
        title: str,
        novel_url: str,
        adapter_key: str,
    ) -> Any: ...

    async def upsert_chapter(
        self,
        *,
        novel_id: Any,
        chapter_index: int,
        title: str,
        raw_text: str,
    ) -> tuple[Any, bool]: ...

    async def existing_chunk_contents(self, chapter_id: Any) -> set[str]: ...

    async def replace_chapter_chunks(self, chapter_id: Any) -> None: ...

    async def add_chunks(
        self,
        *,
        novel_id: Any,
        chapter_id: Any,
        pieces: list[TextChunk],
        vectors: list[list[float]],
    ) -> int: ...

    async def commit(self) -> None: ...


class SqlAlchemyIngestStore:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_novel(
        self,
        *,
        title: str,
        novel_url: str,
        adapter_key: str,
    ) -> Novel:
        result = await self.session.execute(
            select(Novel).where(
                Novel.source_url == novel_url,
                Novel.adapter_key == adapter_key,
            )
        )
        novel = result.scalar_one_or_none()
        if novel is None:
            novel = Novel(
                id=uuid.uuid4(),
                title=title,
                source_url=novel_url,
                adapter_key=adapter_key,
                is_canon=False,
            )
            self.session.add(novel)
            await self.session.flush()
            return novel

        novel.title = title
        novel.is_canon = False
        await self.session.flush()
        return novel

    async def upsert_chapter(
        self,
        *,
        novel_id: uuid.UUID,
        chapter_index: int,
        title: str,
        raw_text: str,
    ) -> tuple[Chapter, bool]:
        result = await self.session.execute(
            select(Chapter).where(
                Chapter.novel_id == novel_id,
                Chapter.chapter_index == chapter_index,
            )
        )
        chapter = result.scalar_one_or_none()
        if chapter is None:
            chapter = Chapter(
                id=uuid.uuid4(),
                novel_id=novel_id,
                chapter_index=chapter_index,
                title=title,
                raw_text=raw_text,
                status=ChapterStatus.DRAFT.value,
            )
            self.session.add(chapter)
            await self.session.flush()
            return chapter, False

        unchanged = chapter.raw_text == raw_text and chapter.title == title
        chapter.title = title
        chapter.raw_text = raw_text
        chapter.updated_at = datetime.now(timezone.utc)
        await self.session.flush()
        return chapter, unchanged

    async def existing_chunk_contents(self, chapter_id: uuid.UUID) -> set[str]:
        result = await self.session.execute(
            select(StyleChunk.content).where(StyleChunk.chapter_id == chapter_id)
        )
        return {row[0] for row in result.all()}

    async def replace_chapter_chunks(self, chapter_id: uuid.UUID) -> None:
        await self.session.execute(
            delete(StyleChunk).where(StyleChunk.chapter_id == chapter_id)
        )

    async def add_chunks(
        self,
        *,
        novel_id: uuid.UUID,
        chapter_id: uuid.UUID,
        pieces: list[TextChunk],
        vectors: list[list[float]],
    ) -> int:
        for piece, vector in zip(pieces, vectors, strict=True):
            self.session.add(
                StyleChunk(
                    id=uuid.uuid4(),
                    novel_id=novel_id,
                    chapter_id=chapter_id,
                    source_type=SourceType.REFERENCE.value,
                    scene_tag=piece.scene_tag,
                    content=piece.content,
                    embedding=vector,
                    weight=1.0,
                )
            )
        await self.session.flush()
        return len(pieces)

    async def commit(self) -> None:
        await self.session.commit()


@dataclass
class MemoryNovel:
    id: uuid.UUID
    title: str
    source_url: str
    adapter_key: str
    is_canon: bool = False


@dataclass
class MemoryChapter:
    id: uuid.UUID
    novel_id: uuid.UUID
    chapter_index: int
    title: str
    raw_text: str


@dataclass
class MemoryChunk:
    novel_id: uuid.UUID
    chapter_id: uuid.UUID
    content: str
    scene_tag: str
    source_type: str
    weight: float
    embedding: list[float]


@dataclass
class MemoryIngestStore:
    """In-memory store used by unit tests."""

    novels: dict[tuple[str, str], MemoryNovel] = field(default_factory=dict)
    chapters: dict[tuple[uuid.UUID, int], MemoryChapter] = field(default_factory=dict)
    chunks: list[MemoryChunk] = field(default_factory=list)
    commits: int = 0

    async def upsert_novel(
        self,
        *,
        title: str,
        novel_url: str,
        adapter_key: str,
    ) -> MemoryNovel:
        key = (novel_url, adapter_key)
        novel = self.novels.get(key)
        if novel is None:
            novel = MemoryNovel(
                id=uuid.uuid4(),
                title=title,
                source_url=novel_url,
                adapter_key=adapter_key,
                is_canon=False,
            )
            self.novels[key] = novel
            return novel
        novel.title = title
        novel.is_canon = False
        return novel

    async def upsert_chapter(
        self,
        *,
        novel_id: uuid.UUID,
        chapter_index: int,
        title: str,
        raw_text: str,
    ) -> tuple[MemoryChapter, bool]:
        key = (novel_id, chapter_index)
        chapter = self.chapters.get(key)
        if chapter is None:
            chapter = MemoryChapter(
                id=uuid.uuid4(),
                novel_id=novel_id,
                chapter_index=chapter_index,
                title=title,
                raw_text=raw_text,
            )
            self.chapters[key] = chapter
            return chapter, False
        unchanged = chapter.raw_text == raw_text and chapter.title == title
        chapter.title = title
        chapter.raw_text = raw_text
        return chapter, unchanged

    async def existing_chunk_contents(self, chapter_id: uuid.UUID) -> set[str]:
        return {chunk.content for chunk in self.chunks if chunk.chapter_id == chapter_id}

    async def replace_chapter_chunks(self, chapter_id: uuid.UUID) -> None:
        self.chunks = [chunk for chunk in self.chunks if chunk.chapter_id != chapter_id]

    async def add_chunks(
        self,
        *,
        novel_id: uuid.UUID,
        chapter_id: uuid.UUID,
        pieces: list[TextChunk],
        vectors: list[list[float]],
    ) -> int:
        for piece, vector in zip(pieces, vectors, strict=True):
            self.chunks.append(
                MemoryChunk(
                    novel_id=novel_id,
                    chapter_id=chapter_id,
                    content=piece.content,
                    scene_tag=piece.scene_tag,
                    source_type=SourceType.REFERENCE.value,
                    weight=1.0,
                    embedding=vector,
                )
            )
        return len(pieces)

    async def commit(self) -> None:
        self.commits += 1


def load_sites_config(path: Path | None = None) -> dict[str, Any]:
    config_path = path or SITES_PATH
    if not config_path.exists():
        return {"sites": []}
    return json.loads(config_path.read_text(encoding="utf-8"))


def selectors_for_adapter(
    adapter_key: str,
    override: dict[str, str] | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, str]:
    selectors: dict[str, str] = {}
    payload = config if config is not None else load_sites_config()
    for site in payload.get("sites", []):
        if site.get("adapter_key") == adapter_key:
            raw = site.get("selectors") or {}
            selectors.update({str(key): str(value) for key, value in raw.items()})
            break
    if override:
        selectors.update(override)
    return selectors


def list_registered_adapters() -> list[dict[str, Any]]:
    config = load_sites_config()
    labels = {
        str(site.get("adapter_key")): site
        for site in config.get("sites", [])
        if site.get("adapter_key")
    }
    listed: list[dict[str, Any]] = []
    for key, adapter_cls in ADAPTERS.items():
        site = labels.get(key, {})
        listed.append(
            {
                "adapter_key": key,
                "label": site.get("label") or key,
                "selectors": site.get("selectors") or {},
                "class_name": adapter_cls.__name__,
            }
        )
    return listed


def build_adapter(
    adapter_key: str,
    *,
    selector_override: dict[str, str] | None = None,
    adapter: SiteAdapter | None = None,
) -> SiteAdapter:
    if adapter is not None:
        return adapter
    adapter_cls = ADAPTERS.get(adapter_key)
    if adapter_cls is None:
        raise ValueError(f"Unknown adapter: {adapter_key}")
    selectors = selectors_for_adapter(adapter_key, selector_override)
    if adapter_cls is ExampleSiteAdapter:
        return ExampleSiteAdapter(selectors=selectors or None, request_delay=1.0)
    return adapter_cls()


async def _ingest_with_store(
    *,
    store: IngestStore,
    site: SiteAdapter,
    adapter_key: str,
    novel_url: str,
    title: str,
    chapter_limit: int | None,
    embed: EmbedFn,
) -> IngestResult:
    chapter_refs = await site.fetch_chapter_list(novel_url, limit=chapter_limit)
    novel = await store.upsert_novel(
        title=title,
        novel_url=novel_url,
        adapter_key=adapter_key,
    )
    chapters_ingested = 0
    chunks_inserted = 0
    chunks_skipped = 0

    for chapter_index, chapter_title, chapter_url in chapter_refs:
        payload = await site.fetch_chapter(chapter_url, chapter_index, chapter_title)
        chapter, unchanged = await store.upsert_chapter(
            novel_id=novel.id,
            chapter_index=payload.chapter_index,
            title=payload.title,
            raw_text=payload.text,
        )
        chapters_ingested += 1
        pieces = chunk_text(payload.text)
        existing = await store.existing_chunk_contents(chapter.id)
        new_pieces = [piece for piece in pieces if piece.content not in existing]
        if unchanged and not new_pieces:
            chunks_skipped += len(pieces)
            continue
        if existing and not unchanged:
            await store.replace_chapter_chunks(chapter.id)
            new_pieces = pieces

        if not new_pieces:
            chunks_skipped += len(pieces)
            continue

        vectors = await embed([piece.content for piece in new_pieces])
        if len(vectors) != len(new_pieces):
            raise RuntimeError("Embedding count did not match chunk count")
        chunks_inserted += await store.add_chunks(
            novel_id=novel.id,
            chapter_id=chapter.id,
            pieces=new_pieces,
            vectors=vectors,
        )
        chunks_skipped += len(pieces) - len(new_pieces)

    await store.commit()
    return IngestResult(
        novel_id=str(novel.id),
        adapter_key=adapter_key,
        chapters_ingested=chapters_ingested,
        chunks_inserted=chunks_inserted,
        chunks_skipped=chunks_skipped,
    )


async def run_ingestion(
    *,
    adapter_key: str,
    novel_url: str,
    title: str,
    chapter_limit: int | None = None,
    selector_override: dict[str, str] | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    embed_fn: EmbedFn | None = None,
    adapter: SiteAdapter | None = None,
    store: IngestStore | None = None,
) -> IngestResult:
    """Fetch, upsert, chunk, embed, and store reference style chunks."""
    embed = embed_fn or embed_texts
    site = build_adapter(
        adapter_key,
        selector_override=selector_override,
        adapter=adapter,
    )
    owns_adapter = adapter is None

    try:
        if store is not None:
            return await _ingest_with_store(
                store=store,
                site=site,
                adapter_key=adapter_key,
                novel_url=novel_url,
                title=title,
                chapter_limit=chapter_limit,
                embed=embed,
            )

        factory = session_factory or SessionLocal
        async with factory() as session:
            return await _ingest_with_store(
                store=SqlAlchemyIngestStore(session),
                site=site,
                adapter_key=adapter_key,
                novel_url=novel_url,
                title=title,
                chapter_limit=chapter_limit,
                embed=embed,
            )
    finally:
        if owns_adapter:
            await site.aclose()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ingest a reference webnovel for local personal style reference."
    )
    parser.add_argument("--adapter", required=True, choices=sorted(ADAPTERS))
    parser.add_argument("--url", required=True, help="Novel source URL")
    parser.add_argument("--title", required=True, help="Novel title")
    parser.add_argument("--limit", type=int, default=None, help="Max chapters to ingest")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = asyncio.run(
        run_ingestion(
            adapter_key=args.adapter,
            novel_url=args.url,
            title=args.title,
            chapter_limit=args.limit,
        )
    )
    print(
        json.dumps(
            {
                "novel_id": result.novel_id,
                "adapter_key": result.adapter_key,
                "chapters_ingested": result.chapters_ingested,
                "chunks_inserted": result.chunks_inserted,
                "chunks_skipped": result.chunks_skipped,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
