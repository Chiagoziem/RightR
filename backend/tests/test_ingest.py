from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from ingest.adapters.base import ChapterPayload, SiteAdapter
from ingest.adapters.example_site import ExampleSiteAdapter
from ingest.chunker import chunk_text, tag_scene
from ingest.runner import MemoryIngestStore, list_registered_adapters, run_ingestion

FIXTURES = Path(__file__).parent / "fixtures"


def _words(count: int, token: str = "word") -> str:
    return " ".join(f"{token}{index}" for index in range(count))


def test_chunker_respects_target_words_and_overlap() -> None:
    paragraphs = [_words(200, f"p{index}-") for index in range(4)]
    text = "\n\n".join(paragraphs)
    chunks = chunk_text(text, target_words=500, overlap_paragraphs=1)

    assert len(chunks) == 3
    assert chunks[0].word_count == 400
    assert paragraphs[1] in chunks[0].content
    assert paragraphs[1] in chunks[1].content
    assert paragraphs[2] in chunks[1].content
    assert paragraphs[2] in chunks[2].content
    assert all(chunk.word_count <= 500 for chunk in chunks)


def test_scene_tag_classification() -> None:
    dialogue = '"Hello there," she said. "Stay close." "I will," he answered. "Always."'
    action = "He raised the sword and struck. She dodged the blade and kicked back."
    lore = "The ancient kingdom kept a prophecy about the royal bloodline and the hidden sect."
    general = "They walked through the quiet town and bought bread before sunset."

    assert tag_scene(dialogue) == "dialogue"
    assert tag_scene(action) == "action"
    assert tag_scene(lore) == "lore"
    assert tag_scene(general) == "general"


def test_example_site_parses_fixture_html() -> None:
    adapter = ExampleSiteAdapter(request_delay=0)
    novel_html = (FIXTURES / "example_novel.html").read_text(encoding="utf-8")
    chapter_html = (FIXTURES / "example_chapter.html").read_text(encoding="utf-8")

    chapters = adapter.parse_chapter_list(
        novel_html,
        "https://example.test/novel/",
        limit=2,
    )
    assert chapters == [
        (1, "Chapter 1: Arrival", "https://example.test/novel/ch-1"),
        (2, "Chapter 2: Market", "https://example.test/novel/ch-2"),
    ]

    payload = adapter.parse_chapter(
        chapter_html,
        "https://example.test/novel/ch-1",
        1,
        "Chapter 1: Arrival",
    )
    assert payload.title == "Chapter 1: Arrival"
    assert "track()" not in payload.text
    assert "Ad slot" not in payload.text
    assert "Chapter nav" not in payload.text
    assert "The rain kept falling on the quiet road." in payload.text
    assert '"Are you coming with me?" she asked.' in payload.text
    assert "\n\n" in payload.text


def test_example_site_selector_override() -> None:
    html = """
    <html><body>
      <div class="toc"><a href="c1.html">One</a></div>
      <div id="body"><p>Custom body text.</p></div>
    </body></html>
    """
    adapter = ExampleSiteAdapter(
        selectors={
            "chapter_list": ".toc a",
            "chapter_content": "#body",
            "chapter_title": "h1",
        },
        request_delay=0,
    )
    chapters = adapter.parse_chapter_list(html, "https://example.test/book/")
    assert chapters == [(1, "One", "https://example.test/book/c1.html")]
    payload = adapter.parse_chapter(html, chapters[0][2], 1, "One")
    assert payload.text == "Custom body text."


class FakeAdapter(SiteAdapter):
    adapter_key = "example_site"

    def __init__(self) -> None:
        super().__init__(request_delay=0)
        self.chapter_text = (
            f"{_words(40, 'open-')}\n\n"
            '"Stay here," Mira said. "The archive is sealed." "Then we wait," Ren answered.\n\n'
            f"{_words(40, 'close-')}"
        )

    async def fetch_chapter_list(
        self,
        novel_url: str,
        *,
        limit: int | None = None,
    ) -> list[tuple[int, str, str]]:
        chapters = [
            (1, "Chapter 1", f"{novel_url.rstrip('/')}/1"),
            (2, "Chapter 2", f"{novel_url.rstrip('/')}/2"),
        ]
        return chapters[:limit] if limit is not None else chapters

    async def fetch_chapter(
        self,
        chapter_url: str,
        chapter_index: int,
        title: str,
    ) -> ChapterPayload:
        return ChapterPayload(
            chapter_index=chapter_index,
            title=title,
            url=chapter_url,
            text=self.chapter_text,
        )


async def _fake_embed(texts: list[str]) -> list[list[float]]:
    return [[0.1] * 384 for _ in texts]


@pytest.mark.asyncio
async def test_run_ingestion_is_idempotent() -> None:
    store = MemoryIngestStore()
    adapter = FakeAdapter()

    first = await run_ingestion(
        adapter_key="example_site",
        novel_url="https://example.test/novel",
        title="Example Novel",
        chapter_limit=2,
        adapter=adapter,
        store=store,
        embed_fn=_fake_embed,
    )
    second = await run_ingestion(
        adapter_key="example_site",
        novel_url="https://example.test/novel",
        title="Example Novel",
        chapter_limit=2,
        adapter=adapter,
        store=store,
        embed_fn=_fake_embed,
    )

    assert first.chapters_ingested == 2
    assert first.chunks_inserted > 0
    assert second.chapters_ingested == 2
    assert second.chunks_inserted == 0
    assert second.chunks_skipped == first.chunks_inserted
    assert len(store.novels) == 1
    assert len(store.chapters) == 2
    assert len(store.chunks) == first.chunks_inserted
    assert all(chunk.source_type == "reference" for chunk in store.chunks)
    assert all(chunk.weight == 1.0 for chunk in store.chunks)
    assert all(len(chunk.embedding) == 384 for chunk in store.chunks)
    novel = next(iter(store.novels.values()))
    assert novel.is_canon is False


@pytest.mark.asyncio
async def test_ingest_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.main import app
    from ingest.runner import IngestResult

    async def fake_run(**kwargs: object) -> IngestResult:
        return IngestResult(
            novel_id="novel-1",
            adapter_key=str(kwargs["adapter_key"]),
            chapters_ingested=2,
            chunks_inserted=3,
            chunks_skipped=0,
        )

    monkeypatch.setattr("app.main.load_embedding_model", lambda: None)
    monkeypatch.setattr("app.routes.ingest.run_ingestion", fake_run)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        listed = await client.get("/ingest/adapters")
        assert listed.status_code == 200
        keys = [item["adapter_key"] for item in listed.json()["adapters"]]
        assert "example_site" in keys
        assert list_registered_adapters()

        ran = await client.post(
            "/ingest/run",
            json={
                "adapter_key": "example_site",
                "novel_url": "https://example.test/novel",
                "title": "Example Novel",
                "chapter_limit": 2,
            },
        )
        assert ran.status_code == 200
        body = ran.json()
        assert body["chapters_ingested"] == 2
        assert body["chunks_inserted"] == 3
