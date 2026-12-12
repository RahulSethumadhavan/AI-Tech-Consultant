"""Pydantic v2 schemas for Knowledge Brain and Conversation/RAG entities."""

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.schemas.common import ORMBaseSchema


class SourceCreateUrl(BaseModel):
    collection_id: Optional[uuid.UUID] = None
    title: Optional[str] = Field(default=None, max_length=512)
    source_url: str = Field(min_length=1)


class SourceRead(ORMBaseSchema):
    id: uuid.UUID
    collection_id: uuid.UUID
    title: str
    source_type: str
    original_filename: Optional[str] = None
    source_url: Optional[str] = None
    mime_type: Optional[str] = None
    file_size_bytes: Optional[int] = None
    checksum: Optional[str] = None
    status: str
    page_count: int
    chunk_count: int
    error_message: Optional[str] = None
    metadata_json: dict[str, Any]
    last_synced_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class DocumentPageRead(ORMBaseSchema):
    id: uuid.UUID
    source_id: uuid.UUID
    page_number: int
    title: Optional[str] = None
    raw_text: str
    cleaned_text: str
    char_count: int
    metadata_json: dict[str, Any]
    created_at: datetime


class DocumentChunkRead(ORMBaseSchema):
    id: uuid.UUID
    source_id: uuid.UUID
    page_id: Optional[uuid.UUID] = None
    chunk_index: int
    content: str
    token_count: int
    char_start: int
    char_end: int
    embedding_model: str
    metadata_json: dict[str, Any]
    created_at: datetime


class IngestionJobRead(ORMBaseSchema):
    id: uuid.UUID
    source_id: uuid.UUID
    job_type: str
    status: str
    total_steps: int
    completed_steps: int
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime


class CitationRead(ORMBaseSchema):
    id: uuid.UUID
    message_id: uuid.UUID
    source_id: uuid.UUID
    page_id: Optional[uuid.UUID] = None
    chunk_id: Optional[uuid.UUID] = None
    citation_number: int
    page_number: Optional[int] = None
    quoted_text: str
    score: Optional[float] = None
    source_title: Optional[str] = None
    source_url: Optional[str] = None
    created_at: datetime


class MessageRead(ORMBaseSchema):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    model_used: Optional[str] = None
    provider_used: Optional[str] = None
    fallback_used: bool
    confidence_score: Optional[float] = None
    feedback: Optional[str] = None
    latency_ms: Optional[int] = None
    citations: list[CitationRead] = Field(default_factory=list)
    created_at: datetime


class ConversationCreate(BaseModel):
    collection_id: Optional[uuid.UUID] = None
    title: str = Field(default="New conversation", max_length=255)
    source_scope_ids: list[str] = Field(default_factory=list)


class ConversationRead(ORMBaseSchema):
    id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    collection_id: Optional[uuid.UUID] = None
    title: str
    source_scope_ids: list[str]
    created_at: datetime
    updated_at: datetime


class EscalationCreate(BaseModel):
    source_entity_type: str = Field(max_length=32)
    source_entity_id: Optional[str] = None
    reason: str = Field(min_length=1)
    severity: str = Field(default="medium", max_length=16)


class EscalationRead(ORMBaseSchema):
    id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    source_entity_type: str
    source_entity_id: Optional[str] = None
    reason: str
    severity: str
    status: str
    assigned_to: Optional[uuid.UUID] = None
    resolution_notes: Optional[str] = None
    resolved_at: Optional[datetime] = None
    created_at: datetime


class SitemapSourceCreate(BaseModel):
    collection_id: Optional[uuid.UUID] = None
    name: str = Field(default="Brilliant Directories Support", min_length=1, max_length=255)
    sitemap_url: str = Field(
        default="https://support.brilliantdirectories.com/support/sitemap.xml",
        min_length=1,
    )
    source_type: str = Field(default="sitemap", max_length=32)
    articles_only: bool = True
    max_concurrency: int = Field(default=5, ge=1, le=20)
    chunk_size: int = Field(default=1000, ge=300, le=3000)
    chunk_overlap: int = Field(default=150, ge=0, le=500)


class SitemapSyncActionOut(BaseModel):
    sitemap_source_id: uuid.UUID
    mode: str
    queued: bool
    status: str
    run: Optional["SitemapSyncRunRead"] = None


class SitemapSourceRead(ORMBaseSchema):
    id: uuid.UUID
    collection_id: uuid.UUID
    name: str
    sitemap_url: str
    source_type: str
    status: str
    is_paused: bool
    connection_status: str
    last_sync_status: str
    total_urls_discovered: int
    ingested_count: int
    failed_count: int
    inactive_count: int
    total_chunks: int
    last_synced_at: Optional[datetime] = None
    last_error: Optional[str] = None
    config_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class SitemapConnectionTestResult(BaseModel):
    sitemap_url: str
    reachable: bool
    robots_allowed: bool
    xml_valid: bool
    total_urls_discovered: int
    article_urls_discovered: int
    nested_sitemaps_count: int
    latency_ms: int
    error: Optional[str] = None


class SitemapArticleRead(ORMBaseSchema):
    id: uuid.UUID
    sitemap_source_id: uuid.UUID
    source_id: Optional[uuid.UUID] = None
    article_url: str
    canonical_url: Optional[str] = None
    article_id: Optional[str] = None
    title: str
    lastmod: Optional[str] = None
    content_hash: Optional[str] = None
    status: str
    is_active: bool
    chunk_count: int
    error_message: Optional[str] = None
    last_status_code: Optional[int] = None
    attempts: int
    last_crawled_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class SitemapSyncRunRead(ORMBaseSchema):
    id: uuid.UUID
    sitemap_source_id: uuid.UUID
    run_type: str
    status: str
    discovered_urls: int
    new_articles: int
    updated_articles: int
    unchanged_articles: int
    deactivated_articles: int
    failed_articles: int
    logs_json: list[dict[str, Any]]
    error_message: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None
    created_at: datetime


class SitemapSyncTriggerRequest(BaseModel):
    max_articles: Optional[int] = Field(default=None, ge=1, le=5000)
    run_in_background: bool = True
