"""Sentence-transformers interface for all-MiniLM-L6-v2 (384-d). Pipeline not wired."""

from typing import Protocol

from app.config import settings

EMBEDDING_DIM = 384


class Embedder(Protocol):
    model_name: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per input string."""
        ...


class MiniLMEmbedder:
    """Stub for sentence-transformers ``all-MiniLM-L6-v2``."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or settings.embedding_model
        self.dim = EMBEDDING_DIM

    def embed(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError(
            "Embedding pipeline is not implemented in this foundation slice."
        )


def get_embedder() -> MiniLMEmbedder:
    return MiniLMEmbedder()
