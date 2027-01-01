from fastapi import FastAPI, HTTPException
from sqlalchemy import text

from app.db import engine

app = FastAPI(title="RightR")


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
