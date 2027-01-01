import os

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://rightr:rightr@localhost:5432/rightr",
)
os.environ.setdefault("ACTIVE_PROVIDER", "gemini")
os.environ.setdefault("GEMINI_MODEL", "gemini-2.0-flash")
os.environ.setdefault("OLLAMA_BASE_URL", "http://localhost:11434")
os.environ.setdefault("OLLAMA_MODEL", "qwen3:4b")
os.environ.setdefault("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
