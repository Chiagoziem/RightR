from __future__ import annotations

import re
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag

from ingest.adapters.base import ChapterPayload, SiteAdapter

DEFAULT_SELECTORS: dict[str, str] = {
    "chapter_list": "ul.chapter-list a, ol.chapter-list a, .chapter-list a",
    "chapter_content": "#chapter-content, .chapter-content, article.chapter",
    "chapter_title": "h1.chapter-title, h1, .chapter-title",
}

STRIP_SELECTORS = (
    "script",
    "style",
    "noscript",
    "nav",
    "header",
    "footer",
    "aside",
    ".ad",
    ".ads",
    ".advertisement",
    "[id*='ad-']",
    "[class*='advert']",
)
WHITESPACE_RE = re.compile(r"[ \t]+")
BLANK_LINES_RE = re.compile(r"\n{3,}")


def _parser() -> str:
    try:
        import lxml  # noqa: F401

        return "lxml"
    except ImportError:
        return "html.parser"


def normalize_paragraphs(text: str) -> str:
    lines = [WHITESPACE_RE.sub(" ", line).strip() for line in text.splitlines()]
    paragraphs: list[str] = []
    buffer: list[str] = []
    for line in lines:
        if not line:
            if buffer:
                paragraphs.append(" ".join(buffer))
                buffer = []
            continue
        buffer.append(line)
    if buffer:
        paragraphs.append(" ".join(buffer))
    cleaned = "\n\n".join(paragraphs)
    return BLANK_LINES_RE.sub("\n\n", cleaned).strip()


class ExampleSiteAdapter(SiteAdapter):
    """Sample HTML adapter. Swap CSS selectors through the constructor or sites.json."""

    adapter_key = "example_site"

    def __init__(
        self,
        selectors: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self.selectors = {**DEFAULT_SELECTORS, **(selectors or {})}

    def parse_chapter_list(
        self,
        html: str,
        novel_url: str,
        *,
        limit: int | None = None,
    ) -> list[tuple[int, str, str]]:
        soup = BeautifulSoup(html, _parser())
        chapters: list[tuple[int, str, str]] = []
        for anchor in soup.select(self.selectors["chapter_list"]):
            if not isinstance(anchor, Tag):
                continue
            href = anchor.get("href")
            if not isinstance(href, str) or not href.strip():
                continue
            title = normalize_paragraphs(anchor.get_text(" ", strip=True)) or href
            chapters.append((len(chapters) + 1, title, urljoin(novel_url, href)))
            if limit is not None and len(chapters) >= limit:
                break
        return chapters

    def parse_chapter(
        self,
        html: str,
        chapter_url: str,
        chapter_index: int,
        title: str,
    ) -> ChapterPayload:
        soup = BeautifulSoup(html, _parser())
        for selector in STRIP_SELECTORS:
            for node in soup.select(selector):
                node.decompose()

        heading = soup.select_one(self.selectors["chapter_title"])
        parsed_title = title
        if isinstance(heading, Tag):
            heading_text = normalize_paragraphs(heading.get_text(" ", strip=True))
            if heading_text:
                parsed_title = heading_text

        content = soup.select_one(self.selectors["chapter_content"])
        if content is None:
            raise ValueError(f"No chapter content found at {chapter_url}")

        paragraphs: list[str] = []
        paragraph_nodes = content.find_all("p")
        if paragraph_nodes:
            for node in paragraph_nodes:
                text = normalize_paragraphs(node.get_text(" ", strip=True))
                if text:
                    paragraphs.append(text)
        else:
            text = normalize_paragraphs(content.get_text("\n", strip=True))
            if text:
                paragraphs.append(text)

        body = "\n\n".join(paragraphs).strip()
        if not body:
            raise ValueError(f"Chapter text was empty at {chapter_url}")
        return ChapterPayload(
            chapter_index=chapter_index,
            title=parsed_title,
            url=chapter_url,
            text=body,
        )

    async def fetch_chapter_list(
        self,
        novel_url: str,
        *,
        limit: int | None = None,
    ) -> list[tuple[int, str, str]]:
        html = await self.fetch_html(novel_url)
        return self.parse_chapter_list(html, novel_url, limit=limit)

    async def fetch_chapter(
        self,
        chapter_url: str,
        chapter_index: int,
        title: str,
    ) -> ChapterPayload:
        html = await self.fetch_html(chapter_url)
        return self.parse_chapter(html, chapter_url, chapter_index, title)

    def describe(self) -> dict[str, Any]:
        return {
            "adapter_key": self.adapter_key,
            "selectors": dict(self.selectors),
        }
