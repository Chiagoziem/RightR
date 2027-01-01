from __future__ import annotations

import asyncio
import sys
import types
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.embeddings import EMBEDDING_DIM, close, embed_text, embed_texts, load_embedding_model, reset
from app.llm import GeminiProvider, OllamaProvider, get_llm_provider
from app.llm.base import LLMConfigError, LLMProviderError, LLMTimeoutError
from app.llm.runtime_settings import RuntimeProviderSettings


class FakeSentenceTransformer:
    instances = 0
    last_encode_kwargs: dict[str, Any] | None = None

    def __init__(self, model_name: str) -> None:
        FakeSentenceTransformer.instances += 1
        self.model_name = model_name

    def encode(
        self,
        texts: list[str],
        batch_size: int = 32,
        normalize_embeddings: bool = False,
        convert_to_numpy: bool = True,
        show_progress_bar: bool = False,
    ) -> list[list[float]]:
        FakeSentenceTransformer.last_encode_kwargs = {
            "batch_size": batch_size,
            "normalize_embeddings": normalize_embeddings,
            "convert_to_numpy": convert_to_numpy,
            "show_progress_bar": show_progress_bar,
        }
        scale = 1.0 / (EMBEDDING_DIM**0.5)
        return [[scale] * EMBEDDING_DIM for _ in texts]


@pytest.fixture(autouse=True)
def _reset_embedding_singleton() -> Any:
    reset()
    FakeSentenceTransformer.instances = 0
    FakeSentenceTransformer.last_encode_kwargs = None
    yield
    close()


@pytest.fixture
def fake_sentence_transformer(monkeypatch: pytest.MonkeyPatch) -> type[FakeSentenceTransformer]:
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = FakeSentenceTransformer  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    return FakeSentenceTransformer


@pytest.mark.asyncio
async def test_embed_text_shape_and_normalize(
    fake_sentence_transformer: type[FakeSentenceTransformer],
) -> None:
    vector = await embed_text("hello world")
    assert len(vector) == 384
    assert all(isinstance(value, float) for value in vector)
    assert fake_sentence_transformer.last_encode_kwargs is not None
    assert fake_sentence_transformer.last_encode_kwargs["normalize_embeddings"] is True


@pytest.mark.asyncio
async def test_embed_texts_batch_and_singleton_cache(
    fake_sentence_transformer: type[FakeSentenceTransformer],
) -> None:
    first = await embed_texts(["a", "b"], batch_size=8)
    second = await embed_texts(["c"])
    load_embedding_model()

    assert len(first) == 2
    assert all(len(row) == 384 for row in first)
    assert len(second) == 1
    assert fake_sentence_transformer.instances == 1
    assert fake_sentence_transformer.last_encode_kwargs is not None
    assert fake_sentence_transformer.last_encode_kwargs["normalize_embeddings"] is True


@pytest.mark.asyncio
async def test_embedding_reset_allows_reload(
    fake_sentence_transformer: type[FakeSentenceTransformer],
) -> None:
    await embed_text("one")
    reset()
    await embed_text("two")
    assert fake_sentence_transformer.instances == 2


class _FakeGeminiModels:
    def __init__(self, *, fail: Exception | None = None, delay: float = 0.0) -> None:
        self.fail = fail
        self.delay = delay
        self.generate_calls: list[dict[str, Any]] = []

    async def generate_content(self, **kwargs: Any) -> SimpleNamespace:
        self.generate_calls.append(kwargs)
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail is not None:
            raise self.fail
        return SimpleNamespace(
            text="gemini-ok",
            candidates=[SimpleNamespace(finish_reason="STOP")],
        )

    async def generate_content_stream(self, **kwargs: Any) -> Any:
        async def _chunks() -> Any:
            yield SimpleNamespace(text="gem")
            yield SimpleNamespace(text="ini")

        return _chunks()

    async def get(self, model: str) -> SimpleNamespace:
        if self.fail is not None:
            raise self.fail
        return SimpleNamespace(name=model)


class FakeGeminiClient:
    def __init__(self, models: _FakeGeminiModels | None = None) -> None:
        self.aio = SimpleNamespace(models=models or _FakeGeminiModels())


@pytest.mark.asyncio
async def test_gemini_generate_and_health() -> None:
    client = FakeGeminiClient()
    provider = GeminiProvider(api_key="test-key", model="gemini-2.0-flash", client=client)

    text = await provider.generate("sys", "user", temperature=0.2, max_tokens=16)
    assert text == "gemini-ok"
    assert provider.last_meta is not None
    assert provider.last_meta.provider == "gemini"
    assert await provider.health_check() is True
    assert client.aio.models.generate_calls[0]["model"] == "gemini-2.0-flash"


@pytest.mark.asyncio
async def test_gemini_missing_key_is_config_error() -> None:
    provider = GeminiProvider(api_key="", model="gemini-2.0-flash")
    with pytest.raises(LLMConfigError):
        await provider.generate("sys", "user")
    assert await provider.health_check() is False


@pytest.mark.asyncio
async def test_gemini_timeout_and_provider_error() -> None:
    slow = GeminiProvider(
        api_key="test-key",
        client=FakeGeminiClient(_FakeGeminiModels(delay=0.05)),
        timeout=0.01,
    )
    with pytest.raises(LLMTimeoutError):
        await slow.generate("sys", "user")

    broken = GeminiProvider(
        api_key="test-key",
        client=FakeGeminiClient(_FakeGeminiModels(fail=RuntimeError("boom"))),
    )
    with pytest.raises(LLMProviderError):
        await broken.generate("sys", "user")


@pytest.mark.asyncio
async def test_gemini_stream() -> None:
    provider = GeminiProvider(api_key="test-key", client=FakeGeminiClient())
    chunks = [chunk async for chunk in provider.stream("sys", "user")]
    assert chunks == ["gem", "ini"]


def _ollama_handler(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "qwen3:4b"}]})
    if request.url.path == "/api/chat":
        import json

        data = json.loads(request.content.decode())
        if data.get("stream"):
            lines = (
                '{"message":{"content":"ol"},"done":false}\n'
                '{"message":{"content":"lama"},"done":true,"done_reason":"stop"}\n'
            )
            return httpx.Response(200, content=lines.encode())
        return httpx.Response(
            200,
            json={"message": {"content": "ollama-ok"}, "done_reason": "stop"},
        )
    return httpx.Response(404, json={"error": "not found"})


@pytest.mark.asyncio
async def test_ollama_generate_health_and_override() -> None:
    transport = httpx.MockTransport(_ollama_handler)
    async with httpx.AsyncClient(transport=transport, base_url="http://ollama.test") as client:
        provider = OllamaProvider(
            base_url="http://ollama.test",
            model="qwen3:4b",
            client=client,
        )
        text = await provider.generate(
            "sys",
            "user",
            model="qwen3:4b",
            base_url="http://lan-ollama:11434",
        )
        assert text == "ollama-ok"
        assert provider.last_meta is not None
        assert provider.last_meta.model == "qwen3:4b"
        assert await provider.health_check() is True


@pytest.mark.asyncio
async def test_ollama_stream_and_errors() -> None:
    transport = httpx.MockTransport(_ollama_handler)
    async with httpx.AsyncClient(transport=transport) as client:
        provider = OllamaProvider(base_url="http://ollama.test", client=client)
        chunks = [chunk async for chunk in provider.stream("sys", "user")]
        assert chunks == ["ol", "lama"]

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as client:
        provider = OllamaProvider(base_url="http://ollama.test", client=client)
        with pytest.raises(LLMTimeoutError):
            await provider.generate("sys", "user")

    def error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "nope"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(error_handler)) as client:
        provider = OllamaProvider(base_url="http://ollama.test", client=client)
        with pytest.raises(LLMProviderError):
            await provider.generate("sys", "user")
        assert await provider.health_check() is False


@pytest.mark.asyncio
async def test_get_llm_provider_switches(monkeypatch: pytest.MonkeyPatch) -> None:
    runtime = RuntimeProviderSettings(
        active_provider="gemini",
        gemini_model="gemini-2.0-flash",
        ollama_model="qwen3:4b",
        ollama_base_url="http://localhost:11434",
        source="database",
    )

    async def fake_load() -> RuntimeProviderSettings:
        return runtime

    monkeypatch.setattr("app.llm.load_runtime_provider_settings", fake_load)

    gemini = await get_llm_provider()
    assert isinstance(gemini, GeminiProvider)
    assert gemini.model == "gemini-2.0-flash"

    ollama = await get_llm_provider(
        provider_name="ollama",
        model_override="qwen3:4b",
        ollama_base_url_override="http://100.64.0.12:11434",
    )
    assert isinstance(ollama, OllamaProvider)
    assert ollama.model == "qwen3:4b"
    assert ollama.base_url == "http://100.64.0.12:11434"


@pytest.mark.asyncio
async def test_runtime_settings_falls_back_to_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.llm import runtime_settings

    class BoomSession:
        async def __aenter__(self) -> Any:
            raise RuntimeError("db down")

        async def __aexit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr(runtime_settings, "SessionLocal", lambda: BoomSession())
    loaded = await runtime_settings.load_runtime_provider_settings()
    assert loaded.source == "config"
    assert loaded.ollama_model == "qwen3:4b"


@pytest.mark.asyncio
async def test_settings_routes_switch_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.main import app
    from app.llm import runtime_settings

    state = RuntimeProviderSettings(
        active_provider="gemini",
        gemini_model="gemini-2.0-flash",
        ollama_model="qwen3:4b",
        ollama_base_url="http://localhost:11434",
        source="database",
    )

    async def fake_load() -> RuntimeProviderSettings:
        return state

    async def fake_update(**kwargs: Any) -> RuntimeProviderSettings:
        nonlocal state
        state = RuntimeProviderSettings(
            active_provider=kwargs.get("active_provider") or state.active_provider,
            gemini_model=kwargs.get("gemini_model") or state.gemini_model,
            ollama_model=kwargs.get("ollama_model") or state.ollama_model,
            ollama_base_url=kwargs.get("ollama_base_url") or state.ollama_base_url,
            source="database",
        )
        return state

    monkeypatch.setattr("app.main.load_embedding_model", lambda: None)
    monkeypatch.setattr("app.routes.settings.load_runtime_provider_settings", fake_load)
    monkeypatch.setattr("app.routes.settings.update_runtime_provider_settings", fake_update)
    monkeypatch.setattr(runtime_settings, "load_runtime_provider_settings", fake_load)

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        current = await client.get("/settings/provider")
        assert current.status_code == 200
        assert current.json()["active_provider"] == "gemini"

        patched = await client.patch(
            "/settings/provider",
            json={
                "active_provider": "ollama",
                "ollama_model": "qwen3:4b",
                "ollama_base_url": "http://100.64.0.12:11434",
            },
        )
        assert patched.status_code == 200
        body = patched.json()
        assert body["active_provider"] == "ollama"
        assert body["ollama_model"] == "qwen3:4b"
        assert body["ollama_base_url"] == "http://100.64.0.12:11434"
