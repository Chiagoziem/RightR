from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class NovelRef:
    title: str
    source_url: str
    adapter_key: str


@dataclass(frozen=True)
class ChapterRef:
    chapter_index: int
    title: str
    source_url: str


class SiteAdapter(ABC):
    """Interface for a source-site adapter. Fetch/parse is not implemented here."""

    key: str

    @abstractmethod
    async def fetch_novel(self, url: str) -> NovelRef:
        raise NotImplementedError

    @abstractmethod
    async def list_chapters(self, novel: NovelRef) -> list[ChapterRef]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_chapter_text(self, chapter: ChapterRef) -> str:
        raise NotImplementedError
