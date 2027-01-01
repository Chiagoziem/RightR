from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx

DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": "RightRPersonalIngest/0.1 (local personal reference)",
    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.8",
}
DEFAULT_DELAY_SECONDS = 1.0
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_SECONDS = 0.75
RETRY_STATUSES = {429, 500, 502, 503, 504}


@dataclass(frozen=True)
class ChapterPayload:
    chapter_index: int
    title: str
    url: str
    text: str


class SiteAdapter(ABC):
    """Pluggable HTML adapter for local personal-reference ingestion."""

    adapter_key: str

    def __init__(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        headers: dict[str, str] | None = None,
        request_delay: float = DEFAULT_DELAY_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
        timeout: float = 30.0,
    ) -> None:
        self.headers = {**DEFAULT_HEADERS, **(headers or {})}
        self.request_delay = request_delay
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.timeout = timeout
        self._client = client
        self._owns_client = client is None
        self._last_request_at = 0.0

    async def aclose(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                headers=self.headers,
                timeout=self.timeout,
                follow_redirects=True,
            )
        return self._client

    async def _respect_delay(self) -> None:
        if self.request_delay <= 0:
            return
        loop = asyncio.get_running_loop()
        now = loop.time()
        wait_for = self._last_request_at + self.request_delay - now
        if wait_for > 0:
            await asyncio.sleep(wait_for)
        self._last_request_at = asyncio.get_running_loop().time()

    async def fetch_html(self, url: str) -> str:
        """GET a page with polite delay and retry/backoff."""
        client = self._get_client()
        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            await self._respect_delay()
            try:
                response = await client.get(url, headers=self.headers)
                if response.status_code in RETRY_STATUSES:
                    raise httpx.HTTPStatusError(
                        f"Retryable status {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                response.raise_for_status()
                return response.text
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_error = exc
                if attempt >= self.max_retries:
                    break
                await asyncio.sleep(self.backoff_seconds * (2 ** (attempt - 1)))
        raise RuntimeError(f"Failed to fetch {url}: {last_error}") from last_error

    @abstractmethod
    async def fetch_chapter_list(
        self,
        novel_url: str,
        *,
        limit: int | None = None,
    ) -> list[tuple[int, str, str]]:
        """Return (chapter_index, title, chapter_url) tuples."""
        raise NotImplementedError

    @abstractmethod
    async def fetch_chapter(
        self,
        chapter_url: str,
        chapter_index: int,
        title: str,
    ) -> ChapterPayload:
        raise NotImplementedError

    def describe(self) -> dict[str, Any]:
        return {"adapter_key": self.adapter_key}
