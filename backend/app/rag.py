"""Retrieval, prompt builder, and style-diff loop. Stub only."""


async def retrieve_style_chunks(
    novel_id: str,
    query: str,
    *,
    limit: int = 8,
) -> list[dict[str, object]]:
    raise NotImplementedError("RAG retrieval is not implemented in this foundation slice.")


async def build_prompt(
    *,
    system_rules: list[str],
    chunks: list[dict[str, object]],
    user_prompt: str,
) -> str:
    raise NotImplementedError("RAG prompt builder is not implemented in this foundation slice.")


async def style_diff_loop(
    *,
    draft: str,
    reference_chunks: list[dict[str, object]],
) -> str:
    raise NotImplementedError("Style-diff loop is not implemented in this foundation slice.")
