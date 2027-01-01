from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy import text

from app.db import engine
from app.embeddings import close as close_embeddings
from app.embeddings import load_embedding_model
from app.routes import chapters_router, ingest_router, scenes_router, settings_router


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    load_embedding_model()
    try:
        yield
    finally:
        close_embeddings()


app = FastAPI(title="RightR", lifespan=lifespan)
app.include_router(settings_router)
app.include_router(ingest_router)
app.include_router(scenes_router)
app.include_router(chapters_router)


@app.get("/health")
async def health() -> dict[str, str | bool]:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            result = await conn.execute(
                text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
            )
            has_vector = bool(result.scalar())
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Postgres unavailable: {exc}",
        ) from exc

    if not has_vector:
        raise HTTPException(status_code=503, detail="pgvector extension is not installed")

    return {"status": "ok", "postgres": True, "pgvector": True}
