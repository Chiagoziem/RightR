from __future__ import annotations

import re
from dataclasses import dataclass

from app.models import SceneTag

TARGET_WORDS = 500
OVERLAP_PARAGRAPHS = 1

DIALOGUE_MARKS = ('"', "“", "”", "‘", "’", "「", "」", "『", "』")
ACTION_KEYWORDS = (
    "slash",
    "slashed",
    "strike",
    "struck",
    "dodge",
    "dodged",
    "punch",
    "punched",
    "kick",
    "kicked",
    "sword",
    "blade",
    "attack",
    "attacked",
    "battle",
    "fought",
    "charge",
    "charged",
    "blood",
    "wound",
)
LORE_KEYWORDS = (
    "kingdom",
    "empire",
    "prophecy",
    "ancient",
    "legend",
    "clan",
    "sect",
    "dynasty",
    "myth",
    "temple",
    "bloodline",
    "cultivation",
    "heavenly",
    "forbidden art",
)
WORD_RE = re.compile(r"\S+")


@dataclass(frozen=True)
class TextChunk:
    content: str
    scene_tag: str
    word_count: int


def split_paragraphs(text: str) -> list[str]:
    parts = re.split(r"\n\s*\n", text.strip())
    return [part.strip() for part in parts if part.strip()]


def word_count(text: str) -> int:
    return len(WORD_RE.findall(text))


def tag_scene(text: str) -> str:
    lowered = text.lower()
    words = max(word_count(text), 1)
    quote_hits = sum(text.count(mark) for mark in DIALOGUE_MARKS)
    quote_density = quote_hits / words
    action_hits = sum(lowered.count(keyword) for keyword in ACTION_KEYWORDS)
    lore_hits = sum(lowered.count(keyword) for keyword in LORE_KEYWORDS)

    if quote_density >= 0.04 or quote_hits >= 4:
        return SceneTag.DIALOGUE.value
    if action_hits >= 2 and action_hits >= lore_hits:
        return SceneTag.ACTION.value
    if lore_hits >= 2:
        return SceneTag.LORE.value
    return SceneTag.GENERAL.value


def chunk_text(
    text: str,
    *,
    target_words: int = TARGET_WORDS,
    overlap_paragraphs: int = OVERLAP_PARAGRAPHS,
) -> list[TextChunk]:
    if target_words < 1:
        raise ValueError("target_words must be >= 1")
    if overlap_paragraphs < 0:
        raise ValueError("overlap_paragraphs must be >= 0")

    paragraphs = split_paragraphs(text)
    if not paragraphs:
        return []

    chunks: list[TextChunk] = []
    start = 0
    while start < len(paragraphs):
        end = start
        total = 0
        while end < len(paragraphs):
            next_count = word_count(paragraphs[end])
            if end > start and total + next_count > target_words:
                break
            total += next_count
            end += 1
            if total >= target_words:
                break

        content = "\n\n".join(paragraphs[start:end])
        chunks.append(
            TextChunk(
                content=content,
                scene_tag=tag_scene(content),
                word_count=word_count(content),
            )
        )
        if end >= len(paragraphs):
            break
        next_start = end - overlap_paragraphs
        start = next_start if next_start > start else end
    return chunks
