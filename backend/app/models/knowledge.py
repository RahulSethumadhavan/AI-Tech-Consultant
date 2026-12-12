"""Knowledge Brain models: Source, DocumentPage, DocumentChunk, IngestionJob."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, List, Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.collection import Collection


class Source(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Ingested document, URL, crawl item, or artifact in the Knowledge Brain."""

    __tablename__ = "sources"

    collection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("collections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    original_filename: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    storage_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    mime_type: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    file_size_bytes: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    checksum: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    collection: Mapped["Collection"] = relationship(back_populates="sources")
    pages: Mapped[List["DocumentPage"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        order_by="DocumentPage.page_number",
    )
    chunks: Mapped[List["DocumentChunk"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
        order_by="DocumentChunk.chunk_index",
    )
    ingestion_jobs: Mapped[List["IngestionJob"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )


class DocumentPage(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Exact page-level text preserved for citation jump and passage highlighting."""

    __tablename__ = "document_pages"
    __table_args__ = (
        Index("ix_document_pages_source_page", "source_id", "page_number", unique=True),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    cleaned_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    source: Mapped["Source"] = relationship(back_populates="pages")
    chunks: Mapped[List["DocumentChunk"]] = relationship(back_populates="page")


class DocumentChunk(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Indexed text chunk storing both pgvector embedding and PostgreSQL tsvector."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        Index("ix_document_chunks_search_tsv", "search_tsv", postgresql_using="gin"),
        Index(
            "ix_document_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    page_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("document_pages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    char_start: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    char_end: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding: Mapped[Optional[list[float]]] = mapped_column(Vector(384), nullable=True)
    embedding_model: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        default="BAAI/bge-small-en-v1.5",
    )
    search_tsv: Mapped[Optional[str]] = mapped_column(TSVECTOR, nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    source: Mapped["Source"] = relationship(back_populates="chunks")
    page: Mapped[Optional["DocumentPage"]] = relationship(back_populates="chunks")


class IngestionJob(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Asynchronous or batch ingestion job tracking for a Source."""

    __tablename__ = "ingestion_jobs"

    source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    total_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped["Source"] = relationship(back_populates="ingestion_jobs")


class SitemapSource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Managed XML sitemap integration (e.g., Brilliant Directories Support)."""

    __tablename__ = "sitemap_sources"

    collection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("collections.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    sitemap_url: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="sitemap")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)
    is_paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    connection_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
    last_sync_status: Mapped[str] = mapped_column(String(32), nullable=False, default="idle")
    total_urls_discovered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ingested_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inactive_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_chunks: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    articles: Mapped[List["SitemapArticle"]] = relationship(
        back_populates="sitemap_source",
        cascade="all, delete-orphan",
    )
    sync_runs: Mapped[List["SitemapSyncRun"]] = relationship(
        back_populates="sitemap_source",
        cascade="all, delete-orphan",
        order_by="SitemapSyncRun.started_at.desc()",
    )


class SitemapArticle(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-article tracking record linked to an indexed Knowledge Brain Source."""

    __tablename__ = "sitemap_articles"
    __table_args__ = (
        Index("ix_sitemap_articles_sitemap_url", "sitemap_source_id", "article_url", unique=True),
    )

    sitemap_source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sitemap_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sources.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    article_url: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    article_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    lastmod: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    content_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_crawled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    sitemap_source: Mapped["SitemapSource"] = relationship(back_populates="articles")


class SitemapSyncRun(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Execution history and audit log for full/incremental/retry sitemap synchronizations."""

    __tablename__ = "sitemap_sync_runs"

    sitemap_source_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("sitemap_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    run_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running", index=True)
    discovered_urls: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_articles: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_articles: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unchanged_articles: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    deactivated_articles: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_articles: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    logs_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    sitemap_source: Mapped["SitemapSource"] = relationship(back_populates="sync_runs")
