import uuid
from datetime import datetime
from enum import StrEnum

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class ChapterStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"


class SourceType(StrEnum):
    REFERENCE = "reference"
    CANON = "canon"


class SceneTag(StrEnum):
    DIALOGUE = "dialogue"
    ACTION = "action"
    LORE = "lore"
    GENERAL = "general"


class ActiveProvider(StrEnum):
    GEMINI = "gemini"
    OLLAMA = "ollama"


class Novel(Base):
    __tablename__ = "novels"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    title: Mapped[str] = mapped_column(String, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String, nullable=True)
    adapter_key: Mapped[str | None] = mapped_column(String, nullable=True)
    is_canon: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    chapters: Mapped[list["Chapter"]] = relationship(back_populates="novel")
    style_chunks: Mapped[list["StyleChunk"]] = relationship(back_populates="novel")
    style_rules: Mapped[list["StyleRule"]] = relationship(back_populates="novel")


class Chapter(Base):
    __tablename__ = "chapters"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'approved')", name="chapters_status_check"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    novel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("novels.id"), nullable=False
    )
    chapter_index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_draft: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String, nullable=False, default=ChapterStatus.DRAFT.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    novel: Mapped[Novel] = relationship(back_populates="chapters")
    style_chunks: Mapped[list["StyleChunk"]] = relationship(back_populates="chapter")


class StyleChunk(Base):
    __tablename__ = "style_chunks"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('reference', 'canon')",
            name="style_chunks_source_type_check",
        ),
        CheckConstraint(
            "scene_tag IN ('dialogue', 'action', 'lore', 'general')",
            name="style_chunks_scene_tag_check",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    novel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("novels.id"), nullable=False
    )
    chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chapters.id"), nullable=True
    )
    source_type: Mapped[str] = mapped_column(String, nullable=False)
    scene_tag: Mapped[str] = mapped_column(
        String, nullable=False, default=SceneTag.GENERAL.value
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)
    weight: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)

    novel: Mapped[Novel] = relationship(back_populates="style_chunks")
    chapter: Mapped[Chapter | None] = relationship(back_populates="style_chunks")


class StyleRule(Base):
    __tablename__ = "style_rules"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    novel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("novels.id"), nullable=False
    )
    rule_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_chapter_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("chapters.id"), nullable=True
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    novel: Mapped[Novel] = relationship(back_populates="style_rules")


class AppSettings(Base):
    __tablename__ = "app_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="app_settings_singleton"),
        CheckConstraint(
            "active_provider IN ('gemini', 'ollama')",
            name="app_settings_active_provider_check",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    active_provider: Mapped[str] = mapped_column(
        String, nullable=False, default=ActiveProvider.GEMINI.value
    )
    gemini_model: Mapped[str | None] = mapped_column(String, nullable=True)
    ollama_model: Mapped[str] = mapped_column(
        String, nullable=False, default="qwen3:4b"
    )
    ollama_base_url: Mapped[str | None] = mapped_column(String, nullable=True)
