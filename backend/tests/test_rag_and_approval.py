from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.llm.base import LLMProvider
from app.models import SourceType
from app.rag import (
    RetrievedChunk,
    assemble_scene_prompt,
    build_scene_prompt,
    extract_style_rules,
    parse_style_rules,
    rank_retrieved_chunks,
    retrieve_style_chunks,
)
from app.routes.chapters import _replace_canon_chunks
from ingest.chunker import TextChunk


def _chunk(
    *,
    source_type: str,
    distance: float,
    weight: float,
    content: str,
    scene_tag: str = "general",
) -> RetrievedChunk:
    return RetrievedChunk(
        id=uuid.uuid4(),
        novel_id=uuid.uuid4(),
        chapter_id=None,
        source_type=source_type,
        scene_tag=scene_tag,
        content=content,
        weight=weight,
        distance=distance,
    )


def test_rank_retrieved_chunks_prefers_canon_then_weight() -> None:
    reference_close = _chunk(
        source_type=SourceType.REFERENCE.value,
        distance=0.05,
        weight=1.0,
        content="reference close",
    )
    canon_farther = _chunk(
        source_type=SourceType.CANON.value,
        distance=0.20,
        weight=1.5,
        content="canon farther",
    )
    canon_weighted = _chunk(
        source_type=SourceType.CANON.value,
        distance=0.30,
        weight=3.0,
        content="canon weighted",
    )

    ranked = rank_retrieved_chunks(
        [reference_close, canon_farther, canon_weighted],
        top_k=2,
    )
    assert [chunk.content for chunk in ranked] == ["canon weighted", "canon farther"]


def test_build_scene_prompt_includes_rules_passages_and_beats() -> None:
    chunk = _chunk(
        source_type="canon",
        distance=0.1,
        weight=1.5,
        content="The hall stayed quiet.",
        scene_tag="dialogue",
    )
    prompt = build_scene_prompt(
        bullet_points=["Mira enters", "Ren refuses"],
        style_rules=["Keep dialogue clipped."],
        chunks=[chunk],
        continuity="They reached the gate.",
        scene_tag="dialogue",
    )
    assert "Keep dialogue clipped." in prompt.user_prompt
    assert "The hall stayed quiet." in prompt.user_prompt
    assert "They reached the gate." in prompt.user_prompt
    assert "- Mira enters" in prompt.user_prompt
    assert "Scene tag: dialogue" in prompt.user_prompt
    assert prompt.retrieved_chunk_ids == [chunk.id]
    assert "established voice" in prompt.system_prompt


def test_parse_style_rules_strips_bullets_and_caps_at_three() -> None:
    raw = """
    Here are the rules:
    1. Prefer short spoken lines.
    - Cut decorative adverbs.
    * Keep the camera close to the viewpoint character.
    4. This extra rule should be dropped.
    """
    assert parse_style_rules(raw) == [
        "Prefer short spoken lines.",
        "Cut decorative adverbs.",
        "Keep the camera close to the viewpoint character.",
    ]


class FakeLLM(LLMProvider):
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.last_meta = None
        self.calls: list[tuple[str, str]] = []

    async def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        self.calls.append((system_prompt, user_prompt))
        return self.reply

    async def health_check(self) -> bool:
        return True


@pytest.mark.asyncio
async def test_extract_style_rules_parses_llm_output() -> None:
    llm = FakeLLM("1. Use shorter sentences.\n2. Prefer concrete verbs.")
    rules = await extract_style_rules("AI draft text", "Author final text", llm)
    assert rules == ["Use shorter sentences.", "Prefer concrete verbs."]
    assert "AI draft text" in llm.calls[0][1]
    assert "Author final text" in llm.calls[0][1]
    assert "Ignore plot facts" in llm.calls[0][0]


class FakeResult:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def all(self) -> list[Any]:
        return self._rows


class FakeRetrieveSession:
    def __init__(self, rows: list[Any]) -> None:
        self.rows = rows
        self.statements: list[Any] = []

    async def execute(self, stmt: Any) -> FakeResult:
        self.statements.append(stmt)
        return FakeResult(self.rows)


@pytest.mark.asyncio
async def test_retrieve_style_chunks_ranks_mocked_pgvector_rows() -> None:
    novel_id = uuid.uuid4()
    reference = SimpleNamespace(
        id=uuid.uuid4(),
        novel_id=novel_id,
        chapter_id=None,
        source_type="reference",
        scene_tag="action",
        content="reference passage",
        weight=1.0,
    )
    canon = SimpleNamespace(
        id=uuid.uuid4(),
        novel_id=novel_id,
        chapter_id=None,
        source_type="canon",
        scene_tag="action",
        content="canon passage",
        weight=1.5,
    )
    session = FakeRetrieveSession([(reference, 0.04), (canon, 0.18)])
    ranked = await retrieve_style_chunks(
        session,  # type: ignore[arg-type]
        [0.1] * 384,
        novel_id=novel_id,
        scene_tag="action",
        top_k=2,
    )
    assert [chunk.source_type for chunk in ranked] == ["canon", "reference"]
    assert session.statements


class FakeApproveSession:
    def __init__(self) -> None:
        self.deleted = 0
        self.added: list[Any] = []

    async def execute(self, _stmt: Any) -> None:
        self.deleted += 1

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        return None


@pytest.mark.asyncio
async def test_reapproval_replaces_canon_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    chapter = SimpleNamespace(id=uuid.uuid4(), novel_id=uuid.uuid4())
    session = FakeApproveSession()

    async def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.2] * 384 for _ in texts]

    monkeypatch.setattr("app.routes.chapters.embed_canon_chunks", fake_embed)
    monkeypatch.setattr(
        "app.routes.chapters.chunk_text",
        lambda _text: [
            TextChunk(content="Approved paragraph one.", scene_tag="general", word_count=3)
        ],
    )

    first = await _replace_canon_chunks(session, chapter, "Approved paragraph one.")  # type: ignore[arg-type]
    second = await _replace_canon_chunks(session, chapter, "Approved paragraph one.")  # type: ignore[arg-type]

    assert first == 1
    assert second == 1
    assert session.deleted == 2
    assert len(session.added) == 2
    assert all(chunk.source_type == "canon" for chunk in session.added)
    assert all(chunk.weight == 1.5 for chunk in session.added)
    assert all(len(chunk.embedding) == 384 for chunk in session.added)


@pytest.mark.asyncio
async def test_assemble_scene_prompt_uses_mocked_retrieval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    novel_id = uuid.uuid4()
    chunk = _chunk(
        source_type="canon",
        distance=0.1,
        weight=1.5,
        content="Canon line.",
    )

    async def fake_embed(_text: str) -> list[float]:
        return [0.3] * 384

    async def fake_retrieve(*_args: Any, **_kwargs: Any) -> list[RetrievedChunk]:
        return [chunk]

    async def fake_rules(*_args: Any, **_kwargs: Any) -> list[Any]:
        return [SimpleNamespace(rule_text="Stay in close third person.")]

    async def fake_continuity(*_args: Any, **_kwargs: Any) -> str:
        return "Previous chapter tail."

    monkeypatch.setattr("app.rag.embed_text", fake_embed)
    monkeypatch.setattr("app.rag.retrieve_style_chunks", fake_retrieve)
    monkeypatch.setattr("app.rag.load_active_style_rules", fake_rules)
    monkeypatch.setattr("app.rag.load_continuity_context", fake_continuity)

    prompt = await assemble_scene_prompt(
        None,  # type: ignore[arg-type]
        novel_id=novel_id,
        bullet_points=["Open the sealed door"],
        scene_tag="lore",
        top_k=6,
    )
    assert "Stay in close third person." in prompt.user_prompt
    assert "Canon line." in prompt.user_prompt
    assert "Previous chapter tail." in prompt.user_prompt
    assert prompt.retrieved_chunk_ids == [chunk.id]
