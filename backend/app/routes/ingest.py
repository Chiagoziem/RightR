from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, HttpUrl

from ingest.runner import list_registered_adapters, run_ingestion

router = APIRouter(prefix="/ingest", tags=["ingest"])


class IngestRunRequest(BaseModel):
    adapter_key: str = Field(min_length=1)
    novel_url: HttpUrl
    title: str = Field(min_length=1)
    chapter_limit: int | None = Field(default=None, ge=1)
    selector_override: dict[str, str] | None = None


class IngestRunResponse(BaseModel):
    novel_id: str
    adapter_key: str
    chapters_ingested: int
    chunks_inserted: int
    chunks_skipped: int


class AdapterListResponse(BaseModel):
    adapters: list[dict[str, Any]]


@router.get("/adapters", response_model=AdapterListResponse)
async def get_ingest_adapters() -> AdapterListResponse:
    return AdapterListResponse(adapters=list_registered_adapters())


@router.post("/run", response_model=IngestRunResponse)
async def post_ingest_run(payload: IngestRunRequest) -> IngestRunResponse:
    try:
        result = await run_ingestion(
            adapter_key=payload.adapter_key,
            novel_url=str(payload.novel_url),
            title=payload.title,
            chapter_limit=payload.chapter_limit,
            selector_override=payload.selector_override,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ingestion failed: {exc}") from exc
    return IngestRunResponse(
        novel_id=result.novel_id,
        adapter_key=result.adapter_key,
        chapters_ingested=result.chapters_ingested,
        chunks_inserted=result.chunks_inserted,
        chunks_skipped=result.chunks_skipped,
    )
