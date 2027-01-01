CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE novels (
    id UUID PRIMARY KEY,
    title TEXT NOT NULL,
    source_url TEXT,
    adapter_key TEXT,
    is_canon BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE chapters (
    id UUID PRIMARY KEY,
    novel_id UUID NOT NULL REFERENCES novels (id),
    chapter_index INTEGER NOT NULL,
    title TEXT,
    raw_text TEXT,
    raw_draft TEXT,
    status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE style_chunks (
    id UUID PRIMARY KEY,
    novel_id UUID NOT NULL REFERENCES novels (id),
    chapter_id UUID REFERENCES chapters (id),
    source_type TEXT NOT NULL CHECK (source_type IN ('reference', 'canon')),
    scene_tag TEXT NOT NULL DEFAULT 'general' CHECK (scene_tag IN ('dialogue', 'action', 'lore', 'general')),
    content TEXT NOT NULL,
    embedding vector(384),
    weight DOUBLE PRECISION NOT NULL DEFAULT 1.0
);

CREATE TABLE style_rules (
    id UUID PRIMARY KEY,
    novel_id UUID NOT NULL REFERENCES novels (id),
    rule_text TEXT NOT NULL,
    source_chapter_id UUID REFERENCES chapters (id),
    active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE app_settings (
    id INTEGER PRIMARY KEY DEFAULT 1 CHECK (id = 1),
    active_provider TEXT NOT NULL DEFAULT 'gemini' CHECK (active_provider IN ('gemini', 'ollama')),
    gemini_model TEXT,
    ollama_model TEXT NOT NULL DEFAULT 'qwen3:4b',
    ollama_base_url TEXT
);

CREATE INDEX style_chunks_embedding_hnsw_idx
    ON style_chunks
    USING hnsw (embedding vector_cosine_ops);

INSERT INTO app_settings (id, active_provider, gemini_model, ollama_model, ollama_base_url)
VALUES (1, 'gemini', 'gemini-2.0-flash', 'qwen3:4b', 'http://localhost:11434');
