from ingest.adapters.base import ChapterRef, NovelRef, SiteAdapter


class ExampleSiteAdapter(SiteAdapter):
    """Placeholder adapter. Replace with a real site implementation later."""

    key = "example_site"

    async def fetch_novel(self, url: str) -> NovelRef:
        raise NotImplementedError("example_site adapter is a stub")

    async def list_chapters(self, novel: NovelRef) -> list[ChapterRef]:
        raise NotImplementedError("example_site adapter is a stub")

    async def fetch_chapter_text(self, chapter: ChapterRef) -> str:
        raise NotImplementedError("example_site adapter is a stub")
