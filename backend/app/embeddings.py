"""Thread-safe sentence-transformers loader for all-MiniLM-L6-v2 (384-d)."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Sequence
from typing import Any, Protocol

from app.config import settings

EMBEDDING_DIM = 384
DEFAULT_BATCH_SIZE = 32

_lock = threading.Lock()
_model: Any | None = None
_model_name: str | None = None


class Embedder(Protocol):
    model_name: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input string."""
        ...


def _as_rows(raw: object, expected: int) -> list[object]:
    if expected == 0:
        return []
    if hasattr(raw, "tolist"):
        converted = raw.tolist()  # type: ignore[union-attr]
        raw = converted
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        raise TypeError(f"Unexpected embedding output type: {type(raw)!r}")
    rows = list(raw)
    if expected == 1 and rows and isinstance(rows[0], (int, float)):
        return [rows]
    return rows


def _to_float_vector(row: object) -> list[float]:
    if hasattr(row, "tolist"):
        converted = row.tolist()  # type: ignore[union-attr]
        values = converted if isinstance(converted, list) else [converted]
    elif isinstance(row, Sequence) and not isinstance(row, (str, bytes)):
        values = list(row)
    else:
        raise TypeError(f"Unexpected embedding row type: {type(row)!r}")
    vector = [float(value) for value in values]
    if len(vector) != EMBEDDING_DIM:
        raise ValueError(
            f"Expected {EMBEDDING_DIM}-d embedding, got {len(vector)} dimensions"
        )
    return vector


def load_embedding_model() -> Any:
    """Load the SentenceTransformer once. Safe to call from startup or workers."""
    global _model, _model_name
    with _lock:
        if _model is not None:
            return _model
        from sentence_transformers import SentenceTransformer

        name = settings.embedding_model
        _model = SentenceTransformer(name)
        _model_name = name
        return _model


def close() -> None:
    """Drop the cached model so tests or shutdown can reload cleanly."""
    reset()


def reset() -> None:
    global _model, _model_name
    with _lock:
        _model = None
        _model_name = None


def get_loaded_model_name() -> str | None:
    with _lock:
        return _model_name


def _encode(texts: list[str], batch_size: int) -> list[list[float]]:
    if not texts:
        return []
    model = load_embedding_model()
    raw = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    return [_to_float_vector(row) for row in _as_rows(raw, len(texts))]


async def embed_text(text: str) -> list[float]:
    vectors = await embed_texts([text])
    return vectors[0]


async def embed_texts(
    texts: list[str],
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> list[list[float]]:
    if batch_size < 1:
        raise ValueError("batch_size must be >= 1")
    return await asyncio.to_thread(_encode, list(texts), batch_size)


class MiniLMEmbedder:
    """Runtime embedder using the process-wide SentenceTransformer singleton."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or settings.embedding_model
        self.dim = EMBEDDING_DIM

    def embed(self, texts: list[str]) -> list[list[float]]:
        return _encode(texts, DEFAULT_BATCH_SIZE)


def get_embedder() -> MiniLMEmbedder:
    return MiniLMEmbedder()
