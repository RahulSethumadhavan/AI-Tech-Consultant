"""Knowledge Brain API v1 endpoints: ingestion, sources, collections, documents, RAG, escalations."""

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.errors import AuthenticationError, NotFoundError, ValidationError
from app.core.security import (
    bearer_scheme,
    get_current_organization,
    get_current_user,
    verify_crawl_token,
)
from app.models.collection import Collection
from app.models.conversation import Conversation, Escalation, Message
from app.models.knowledge import (
    DocumentPage,
    IngestionJob,
    SitemapArticle,
    SitemapSource,
    SitemapSyncRun,
    Source,
)
from app.models.organization import Organization
from app.models.user import User
from app.schemas.common import CollectionCreate, CollectionRead
from app.schemas.knowledge import (
    ConversationRead,
    DocumentPageRead,
    EscalationRead,
    IngestionJobRead,
    MessageRead,
    SitemapArticleRead,
    SitemapConnectionTestResult,
    SitemapSourceCreate,
    SitemapSourceRead,
    SitemapSyncActionOut,
    SitemapSyncRunRead,
    SitemapSyncTriggerRequest,
    SourceRead,
)
from app.services.knowledge.embedder import get_embedder, reindex_chunks
from app.services.knowledge.ingestion import (
    ingest_uploaded_file,
    ingest_url,
    run_scheduled_ingestion,
)
from app.services.knowledge.rag import answer_knowledge_query
from app.services.knowledge.sitemap_sync import (
    SitemapSyncService,
    _refresh_sitemap_counters,
    run_sitemap_sync_background,
)

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


# --- Request / Response Schemas ---


class KnowledgeQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[uuid.UUID] = None
    collection_id: Optional[uuid.UUID] = None
    source_ids: Optional[list[uuid.UUID]] = None
    top_k: int = Field(default=6, ge=1, le=20)


class QueryCitationOut(BaseModel):
    citation_id: uuid.UUID
    citation_number: int
    source_id: uuid.UUID
    source_title: str
    page_id: Optional[uuid.UUID] = None
    page_number: Optional[int] = None
    chunk_id: uuid.UUID
    quoted_text: str
    score: float
    source_url: Optional[str] = None


class KnowledgeQueryResponse(BaseModel):
    conversation_id: uuid.UUID
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    answer: str
    insufficient_evidence: bool
    confidence_score: float
    model_used: Optional[str] = None
    provider_used: Optional[str] = None
    fallback_used: bool = False
    latency_ms: int
    citations: list[QueryCitationOut] = Field(default_factory=list)
    verified_chunk_ids: list[str] = Field(default_factory=list)
    rejected_chunk_ids: list[str] = Field(default_factory=list)
    escalation_id: Optional[uuid.UUID] = None


class MessageFeedbackRequest(BaseModel):
    feedback: Literal["up", "down", "positive", "negative"]


class BulkDeleteSourcesRequest(BaseModel):
    source_ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)


class BulkDeleteConversationsRequest(BaseModel):
    conversation_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class SourceCrawlRequest(BaseModel):
    collection_id: Optional[uuid.UUID] = None
    title: Optional[str] = Field(default=None, max_length=512)
    source_url: str = Field(min_length=1)
    max_depth: int = Field(default=1, ge=0, le=4)
    max_pages: int = Field(default=15, ge=1, le=100)
    include_sitemap: bool = True


class SourceIngestResponse(BaseModel):
    source: Optional[SourceRead] = None
    job: Optional[IngestionJobRead] = None
    skipped_duplicate: bool = False
    sources: list[SourceRead] = Field(default_factory=list)
    jobs: list[IngestionJobRead] = Field(default_factory=list)
    skipped_urls: list[str] = Field(default_factory=list)
    failed_urls: list[dict[str, Any]] = Field(default_factory=list)
    discovered_count: int = 0


class IngestionRunRequest(BaseModel):
    collection_id: Optional[uuid.UUID] = None
    source_ids: Optional[list[uuid.UUID]] = None


class IngestionRunResponse(BaseModel):
    targeted_sources: int
    processed_sources: int
    skipped_sources: int
    failed_sources: int
    jobs: list[IngestionJobRead] = Field(default_factory=list)


class IngestionStatusResponse(BaseModel):
    jobs: list[IngestionJobRead]
    summary: dict[str, int]


class EscalationResolveRequest(BaseModel):
    resolution_notes: Optional[str] = None
    status: Literal["resolved", "dismissed"] = "resolved"


class ReindexRequest(BaseModel):
    source_id: Optional[uuid.UUID] = None
    collection_id: Optional[uuid.UUID] = None
    model_name: Optional[str] = None
    force: bool = False


class ReindexResponse(BaseModel):
    model: str
    dimension: int
    total_inspected: int
    reindexed_chunks: int
    skipped_chunks: int
    sources_updated: int


# --- Dependencies ---


async def require_user_or_crawl_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    """Authenticate either a scheduled CRAWL_API_TOKEN Bearer token or a JWT user."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Bearer JWT or crawl API token required")
    try:
        verify_crawl_token(credentials)
        return None
    except AuthenticationError:
        return await get_current_user(credentials=credentials, db=db)


# --- Conversational RAG Endpoints ---


@router.post("/query", response_model=KnowledgeQueryResponse)
async def query_knowledge_brain(
    payload: KnowledgeQueryRequest,
    current_user: User = Depends(get_current_user),
    current_org: Organization = Depends(get_current_organization),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeQueryResponse:
    """Answer a question strictly grounded in indexed Knowledge Brain chunks."""
    res = await answer_knowledge_query(
        db,
        query=payload.query,
        user_id=current_user.id,
        organization_id=current_org.id,
        conversation_id=payload.conversation_id,
        collection_id=payload.collection_id,
        source_ids=payload.source_ids,
        top_k=payload.top_k,
    )
    return KnowledgeQueryResponse(
        conversation_id=res.conversation_id,
        user_message_id=res.user_message_id,
        assistant_message_id=res.assistant_message_id,
        answer=res.answer,
        insufficient_evidence=res.insufficient_evidence,
        confidence_score=res.confidence_score,
        model_used=res.model_used,
        provider_used=res.provider_used,
        fallback_used=res.fallback_used,
        latency_ms=res.latency_ms,
        citations=[
            QueryCitationOut(
                citation_id=c.citation_id,
                citation_number=c.citation_number,
                source_id=c.source_id,
                source_title=c.source_title,
                page_id=c.page_id,
                page_number=c.page_number,
                chunk_id=c.chunk_id,
                quoted_text=c.quoted_text,
                score=c.score,
                source_url=c.source_url,
            )
            for c in res.citations
        ],
        verified_chunk_ids=res.verified_chunk_ids,
        rejected_chunk_ids=res.rejected_chunk_ids,
        escalation_id=res.escalation_id,
    )


@router.get("/conversations", response_model=list[ConversationRead])
async def list_conversations(
    collection_id: Optional[uuid.UUID] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _current_user: User = Depends(get_current_user),
    current_org: Organization = Depends(get_current_organization),
    db: AsyncSession = Depends(get_db),
) -> list[ConversationRead]:
    """List Knowledge Brain chat conversations."""
    stmt = (
        select(Conversation)
        .where(Conversation.organization_id == current_org.id)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    if collection_id is not None:
        stmt = stmt.where(Conversation.collection_id == collection_id)
    res = await db.execute(stmt)
    return [ConversationRead.model_validate(row) for row in res.scalars().all()]


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageRead])
async def get_conversation_messages(
    conversation_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MessageRead]:
    """Return ordered messages and citations for a Knowledge Brain conversation."""
    conv_res = await db.execute(select(Conversation).where(Conversation.id == conversation_id))
    if conv_res.scalar_one_or_none() is None:
        raise NotFoundError(f"Conversation '{conversation_id}' not found")

    stmt = (
        select(Message)
        .options(selectinload(Message.citations))
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    res = await db.execute(stmt)
    messages = list(res.scalars().all())
    source_ids = {
        cit.source_id
        for msg in messages
        for cit in (msg.citations or [])
        if cit.source_id is not None
    }
    source_meta: dict[uuid.UUID, tuple[str, Optional[str]]] = {}
    if source_ids:
        src_rows = await db.execute(
            select(Source.id, Source.title, Source.source_url).where(Source.id.in_(source_ids))
        )
        source_meta = {row[0]: (row[1], row[2]) for row in src_rows.all()}

    out: list[MessageRead] = []
    for msg in messages:
        msg_read = MessageRead.model_validate(msg)
        for cit_read in msg_read.citations:
            meta = source_meta.get(cit_read.source_id)
            if meta is not None:
                cit_read.source_title = meta[0]
                cit_read.source_url = meta[1]
        out.append(msg_read)
    return out


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete a single Knowledge Brain conversation and its messages/citations."""
    res = await db.execute(select(Conversation).where(Conversation.id == conversation_id))
    conv = res.scalar_one_or_none()
    if conv is None:
        raise NotFoundError(f"Conversation '{conversation_id}' not found")
    await db.delete(conv)
    await db.commit()
    return {"deleted": True, "id": str(conversation_id)}


@router.post("/conversations/bulk-delete")
async def bulk_delete_conversations(
    payload: BulkDeleteConversationsRequest,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete multiple Knowledge Brain conversations in one transaction."""
    res = await db.execute(
        select(Conversation).where(Conversation.id.in_(payload.conversation_ids))
    )
    convs = list(res.scalars().all())
    deleted_ids = [str(c.id) for c in convs]
    for conv in convs:
        await db.delete(conv)
    await db.commit()
    return {"deleted": True, "deleted_count": len(convs), "deleted_ids": deleted_ids}


@router.post("/messages/{message_id}/feedback", response_model=MessageRead)
async def submit_message_feedback(
    message_id: uuid.UUID,
    payload: MessageFeedbackRequest,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MessageRead:
    """Record thumbs-up/down consultant feedback on an assistant message."""
    stmt = select(Message).options(selectinload(Message.citations)).where(Message.id == message_id)
    res = await db.execute(stmt)
    msg = res.scalar_one_or_none()
    if msg is None:
        raise NotFoundError(f"Message '{message_id}' not found")

    normalized = "up" if payload.feedback in {"up", "positive"} else "down"
    msg.feedback = normalized
    await db.commit()
    await db.refresh(msg)
    return MessageRead.model_validate(msg)


# --- Sources & Collections Endpoints ---


@router.post("/sources", response_model=SourceIngestResponse, status_code=status.HTTP_201_CREATED)
async def create_source(
    request: Request,
    _current_user: User = Depends(get_current_user),
    current_org: Organization = Depends(get_current_organization),
    db: AsyncSession = Depends(get_db),
) -> SourceIngestResponse:
    """Ingest either a multipart uploaded file or a JSON URL/sitemap crawl request."""
    content_type = request.headers.get("content-type", "").lower()

    if "multipart/form-data" in content_type:
        form = await request.form()
        uploaded = form.get("file")
        if uploaded is None or not hasattr(uploaded, "read"):
            raise ValidationError("Multipart upload must include a 'file' field")
        assert isinstance(uploaded, UploadFile) or hasattr(uploaded, "read")

        raw_collection_id = form.get("collection_id")
        collection_uuid: Optional[uuid.UUID] = None
        if raw_collection_id:
            try:
                collection_uuid = uuid.UUID(str(raw_collection_id))
            except ValueError as exc:
                raise ValidationError("Invalid collection_id UUID") from exc

        raw_title = form.get("title")
        title_str = str(raw_title).strip() if raw_title else None

        content_bytes = await uploaded.read()
        outcome = await ingest_uploaded_file(
            db,
            filename=uploaded.filename or "upload.txt",
            content_bytes=content_bytes,
            collection_id=collection_uuid,
            organization_id=current_org.id,
            title=title_str,
            mime_type=getattr(uploaded, "content_type", None),
        )
        src_read = SourceRead.model_validate(outcome["source"])
        job_read = IngestionJobRead.model_validate(outcome["job"])
        return SourceIngestResponse(
            source=src_read,
            job=job_read,
            skipped_duplicate=bool(outcome["skipped_duplicate"]),
            sources=[src_read],
            jobs=[job_read],
        )

    try:
        body = await request.json()
    except Exception as exc:
        raise ValidationError("Expected JSON body or multipart/form-data upload") from exc

    crawl_req = SourceCrawlRequest.model_validate(body)
    outcome = await ingest_url(
        db,
        source_url=crawl_req.source_url,
        collection_id=crawl_req.collection_id,
        organization_id=current_org.id,
        title=crawl_req.title,
        max_depth=crawl_req.max_depth,
        max_pages=crawl_req.max_pages,
        include_sitemap=crawl_req.include_sitemap,
    )
    sources_read = [SourceRead.model_validate(s) for s in outcome["sources"]]
    jobs_read = [IngestionJobRead.model_validate(j) for j in outcome["jobs"]]
    return SourceIngestResponse(
        source=sources_read[0] if sources_read else None,
        job=jobs_read[0] if jobs_read else None,
        skipped_duplicate=bool(outcome["skipped_urls"] and not sources_read),
        sources=sources_read,
        jobs=jobs_read,
        skipped_urls=outcome["skipped_urls"],
        failed_urls=outcome["failed_urls"],
        discovered_count=outcome["discovered_count"],
    )


@router.get("/sources", response_model=list[SourceRead])
async def list_sources(
    collection_id: Optional[uuid.UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    source_type: Optional[str] = Query(default=None),
    include_inactive: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    _current_user: User = Depends(get_current_user),
    current_org: Organization = Depends(get_current_organization),
    db: AsyncSession = Depends(get_db),
) -> list[SourceRead]:
    """List ingested Knowledge Brain sources with optional collection/status filters."""
    stmt = (
        select(Source)
        .where(Source.organization_id == current_org.id)
        .order_by(Source.created_at.desc())
        .limit(limit)
    )
    if not include_inactive:
        stmt = stmt.where(Source.is_active.is_(True))
    if collection_id is not None:
        stmt = stmt.where(Source.collection_id == collection_id)
    if status_filter:
        stmt = stmt.where(Source.status == status_filter)
    if source_type:
        stmt = stmt.where(Source.source_type == source_type)

    res = await db.execute(stmt)
    return [SourceRead.model_validate(row) for row in res.scalars().all()]


@router.delete("/sources/{source_id}")
async def delete_source(
    source_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete a Knowledge Brain source and cascade its pages, chunks, and jobs."""
    res = await db.execute(select(Source).where(Source.id == source_id))
    source = res.scalar_one_or_none()
    if source is None:
        raise NotFoundError(f"Source '{source_id}' not found")

    if source.storage_path:
        try:
            path = Path(source.storage_path)
            if path.is_file():
                path.unlink()
        except OSError:
            pass

    sitemap_id_raw = (source.metadata_json or {}).get("sitemap_source_id")
    await db.execute(
        update(SitemapArticle)
        .where(SitemapArticle.source_id == source_id)
        .values(source_id=None, is_active=False, status="inactive", chunk_count=0)
    )
    await db.delete(source)
    await db.flush()

    if sitemap_id_raw:
        try:
            sm_uuid = uuid.UUID(str(sitemap_id_raw))
            sm_res = await db.execute(select(SitemapSource).where(SitemapSource.id == sm_uuid))
            sm_obj = sm_res.scalar_one_or_none()
            if sm_obj is not None:
                await _refresh_sitemap_counters(db, sm_obj)
        except (ValueError, TypeError):
            pass

    await db.commit()
    return {"deleted": True, "id": str(source_id)}


@router.post("/sources/bulk-delete")
async def bulk_delete_sources(
    payload: BulkDeleteSourcesRequest,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Bulk-delete selected Knowledge Brain sources and refresh linked sitemap counters."""
    res = await db.execute(select(Source).where(Source.id.in_(payload.source_ids)))
    sources = list(res.scalars().all())
    if not sources:
        return {"deleted": True, "deleted_count": 0, "deleted_ids": []}

    deleted_uuid_list = [s.id for s in sources]
    deleted_ids = [str(sid) for sid in deleted_uuid_list]
    affected_sitemap_ids: set[uuid.UUID] = set()

    for src in sources:
        if src.storage_path:
            try:
                path = Path(src.storage_path)
                if path.is_file():
                    path.unlink()
            except OSError:
                pass
        raw_sm_id = (src.metadata_json or {}).get("sitemap_source_id")
        if raw_sm_id:
            try:
                affected_sitemap_ids.add(uuid.UUID(str(raw_sm_id)))
            except (ValueError, TypeError):
                pass

    await db.execute(
        update(SitemapArticle)
        .where(SitemapArticle.source_id.in_(deleted_uuid_list))
        .values(source_id=None, is_active=False, status="inactive", chunk_count=0)
    )
    for src in sources:
        await db.delete(src)
    await db.flush()

    if affected_sitemap_ids:
        sm_res = await db.execute(
            select(SitemapSource).where(SitemapSource.id.in_(affected_sitemap_ids))
        )
        for sm_obj in sm_res.scalars().all():
            await _refresh_sitemap_counters(db, sm_obj)

    await db.commit()
    return {"deleted": True, "deleted_count": len(sources), "deleted_ids": deleted_ids}


@router.get("/collections", response_model=list[CollectionRead])
async def list_collections(
    _current_user: User = Depends(get_current_user),
    current_org: Organization = Depends(get_current_organization),
    db: AsyncSession = Depends(get_db),
) -> list[CollectionRead]:
    """List Knowledge Brain collections."""
    stmt = (
        select(Collection)
        .where(Collection.organization_id == current_org.id)
        .order_by(Collection.is_default.desc(), Collection.created_at.asc())
    )
    res = await db.execute(stmt)
    return [CollectionRead.model_validate(row) for row in res.scalars().all()]


@router.post("/collections", response_model=CollectionRead, status_code=status.HTTP_201_CREATED)
async def create_collection(
    payload: CollectionCreate,
    current_user: User = Depends(get_current_user),
    current_org: Organization = Depends(get_current_organization),
    db: AsyncSession = Depends(get_db),
) -> CollectionRead:
    """Create a new Knowledge Brain collection."""
    collection = Collection(
        name=payload.name.strip(),
        description=payload.description,
        owner_id=current_user.id,
        organization_id=current_org.id,
        is_default=payload.is_default,
    )
    db.add(collection)
    await db.commit()
    await db.refresh(collection)
    return CollectionRead.model_validate(collection)


# --- Ingestion & Reindex Endpoints ---


@router.post("/ingestion/run", response_model=IngestionRunResponse)
async def run_ingestion(
    payload: Optional[IngestionRunRequest] = Body(default=None),
    _actor: Optional[User] = Depends(require_user_or_crawl_token),
    db: AsyncSession = Depends(get_db),
) -> IngestionRunResponse:
    """Trigger incremental crawl/ingestion run (JWT user OR CRAWL_API_TOKEN Bearer)."""
    req = payload or IngestionRunRequest()
    outcome = await run_scheduled_ingestion(
        db,
        collection_id=req.collection_id,
        source_ids=req.source_ids,
    )
    return IngestionRunResponse(
        targeted_sources=outcome["targeted_sources"],
        processed_sources=outcome["processed_sources"],
        skipped_sources=outcome["skipped_sources"],
        failed_sources=outcome["failed_sources"],
        jobs=[IngestionJobRead.model_validate(j) for j in outcome["jobs"]],
    )


@router.get("/ingestion/status", response_model=IngestionStatusResponse)
async def get_ingestion_status(
    source_id: Optional[uuid.UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    _actor: Optional[User] = Depends(require_user_or_crawl_token),
    db: AsyncSession = Depends(get_db),
) -> IngestionStatusResponse:
    """Return recent IngestionJob statuses and summary counts."""
    stmt = select(IngestionJob).order_by(IngestionJob.created_at.desc()).limit(limit)
    if source_id is not None:
        stmt = stmt.where(IngestionJob.source_id == source_id)
    if status_filter:
        stmt = stmt.where(IngestionJob.status == status_filter)

    res = await db.execute(stmt)
    jobs = [IngestionJobRead.model_validate(row) for row in res.scalars().all()]

    summary = {"total": len(jobs), "queued": 0, "running": 0, "completed": 0, "skipped": 0, "failed": 0}
    for j in jobs:
        if j.status in summary:
            summary[j.status] += 1

    return IngestionStatusResponse(jobs=jobs, summary=summary)


@router.post("/reindex", response_model=ReindexResponse)
async def trigger_reindex(
    payload: Optional[ReindexRequest] = Body(default=None),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReindexResponse:
    """Re-compute chunk embeddings when the embedding model changes or when forced."""
    req = payload or ReindexRequest()
    embedder = get_embedder(model_name=req.model_name)
    summary = await reindex_chunks(
        db,
        embedder=embedder,
        source_id=req.source_id,
        collection_id=req.collection_id,
        force=req.force,
    )
    return ReindexResponse(**summary)


# --- Document Viewer Endpoints ---


@router.get("/documents/{document_id}", response_model=SourceRead)
async def get_document(
    document_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SourceRead:
    """Return metadata for a specific ingested document/source."""
    res = await db.execute(select(Source).where(Source.id == document_id))
    source = res.scalar_one_or_none()
    if source is None:
        raise NotFoundError(f"Document '{document_id}' not found")
    return SourceRead.model_validate(source)


@router.get("/documents/{document_id}/pages", response_model=list[DocumentPageRead])
async def get_document_pages(
    document_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[DocumentPageRead]:
    """Return ordered page-level extracted text for citation jumping and viewer rendering."""
    src_res = await db.execute(select(Source).where(Source.id == document_id))
    if src_res.scalar_one_or_none() is None:
        raise NotFoundError(f"Document '{document_id}' not found")

    stmt = (
        select(DocumentPage)
        .where(DocumentPage.source_id == document_id)
        .order_by(DocumentPage.page_number.asc())
    )
    res = await db.execute(stmt)
    return [DocumentPageRead.model_validate(p) for p in res.scalars().all()]


@router.get("/documents/{document_id}/file")
async def get_document_file(
    document_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Serve the stored original document binary or reconstructed plain text."""
    res = await db.execute(select(Source).where(Source.id == document_id))
    source = res.scalar_one_or_none()
    if source is None:
        raise NotFoundError(f"Document '{document_id}' not found")

    if source.storage_path:
        file_path = Path(source.storage_path)
        if file_path.is_file():
            return FileResponse(
                path=str(file_path),
                media_type=source.mime_type or "application/octet-stream",
                filename=source.original_filename or file_path.name,
            )

    pages_res = await db.execute(
        select(DocumentPage)
        .where(DocumentPage.source_id == document_id)
        .order_by(DocumentPage.page_number.asc())
    )
    pages = list(pages_res.scalars().all())
    if not pages:
        raise NotFoundError(f"Stored file not available for document '{document_id}'")

    text_body = "\n\n".join(p.cleaned_text for p in pages if p.cleaned_text)
    return Response(content=text_body, media_type="text/plain; charset=utf-8")


# --- Escalation Endpoints ---


@router.get("/escalations", response_model=list[EscalationRead])
async def list_escalations(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    source_entity_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _current_user: User = Depends(get_current_user),
    current_org: Organization = Depends(get_current_organization),
    db: AsyncSession = Depends(get_db),
) -> list[EscalationRead]:
    """List human-in-the-loop escalations."""
    stmt = (
        select(Escalation)
        .where(Escalation.organization_id == current_org.id)
        .order_by(Escalation.created_at.desc())
        .limit(limit)
    )
    if status_filter:
        stmt = stmt.where(Escalation.status == status_filter)
    if source_entity_type:
        stmt = stmt.where(Escalation.source_entity_type == source_entity_type)

    res = await db.execute(stmt)
    return [EscalationRead.model_validate(row) for row in res.scalars().all()]


@router.post("/escalations/{escalation_id}/resolve", response_model=EscalationRead)
async def resolve_escalation(
    escalation_id: uuid.UUID,
    payload: Optional[EscalationResolveRequest] = Body(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> EscalationRead:
    """Mark an open escalation as resolved or dismissed with optional notes."""
    res = await db.execute(select(Escalation).where(Escalation.id == escalation_id))
    escalation = res.scalar_one_or_none()
    if escalation is None:
        raise NotFoundError(f"Escalation '{escalation_id}' not found")

    req = payload or EscalationResolveRequest()
    escalation.status = req.status
    escalation.resolution_notes = req.resolution_notes
    escalation.assigned_to = current_user.id
    escalation.resolved_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(escalation)
    return EscalationRead.model_validate(escalation)


# --- Sitemap Integration Endpoints (e.g., Brilliant Directories Support) ---


@router.get("/sitemaps", response_model=list[SitemapSourceRead])
async def list_sitemap_sources(
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SitemapSourceRead]:
    """List configured XML sitemap sources and live synchronization counters."""
    res = await db.execute(select(SitemapSource).order_by(SitemapSource.created_at.desc()))
    return [SitemapSourceRead.model_validate(row) for row in res.scalars().all()]


@router.post("/sitemaps", response_model=SitemapSourceRead, status_code=status.HTTP_201_CREATED)
async def create_sitemap_source(
    payload: Optional[SitemapSourceCreate] = Body(default=None),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SitemapSourceRead:
    """Create or return an existing XML sitemap source (defaults to Brilliant Directories Support)."""
    req = payload or SitemapSourceCreate()
    service = SitemapSyncService()
    sitemap = await service.create_or_get_source(db, req)
    return SitemapSourceRead.model_validate(sitemap)


@router.get("/sitemaps/{sitemap_id}", response_model=SitemapSourceRead)
@router.get("/sitemaps/{sitemap_id}/status", response_model=SitemapSourceRead)
async def get_sitemap_source_status(
    sitemap_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SitemapSourceRead:
    """Return status, discovery count, indexed count, failed count, and chunk total."""
    res = await db.execute(select(SitemapSource).where(SitemapSource.id == sitemap_id))
    sitemap = res.scalar_one_or_none()
    if sitemap is None:
        raise NotFoundError(f"Sitemap source '{sitemap_id}' not found")
    return SitemapSourceRead.model_validate(sitemap)


@router.post("/sitemaps/{sitemap_id}/test", response_model=SitemapConnectionTestResult)
async def test_sitemap_connectivity(
    sitemap_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SitemapConnectionTestResult:
    """Verify live reachability, robots.txt allowance, XML validity, and discovered URL counts."""
    service = SitemapSyncService()
    result = await service.test_connection(db, sitemap_id)
    return SitemapConnectionTestResult(**result)


async def _handle_sitemap_sync_action(
    sitemap_id: uuid.UUID,
    mode: str,
    payload: Optional[SitemapSyncTriggerRequest],
    background_tasks: BackgroundTasks,
    db: AsyncSession,
) -> SitemapSyncActionOut:
    res = await db.execute(select(SitemapSource).where(SitemapSource.id == sitemap_id))
    sitemap = res.scalar_one_or_none()
    if sitemap is None:
        raise NotFoundError(f"Sitemap source '{sitemap_id}' not found")
    if sitemap.is_paused:
        raise ValidationError(
            f"Sitemap source '{sitemap.name}' is paused. Resume it before starting a sync."
        )

    req = payload or SitemapSyncTriggerRequest()
    if req.run_in_background:
        sitemap.last_sync_status = "queued"
        sitemap.last_error = None
        await db.commit()
        background_tasks.add_task(
            run_sitemap_sync_background,
            sitemap_id,
            mode=mode,
            max_articles=req.max_articles,
        )
        return SitemapSyncActionOut(
            sitemap_source_id=sitemap_id,
            mode=mode,
            queued=True,
            status="queued",
            run=None,
        )

    service = SitemapSyncService()
    sync_run = await service.run_sync(
        db,
        sitemap_id,
        mode=mode,
        max_articles=req.max_articles,
    )
    return SitemapSyncActionOut(
        sitemap_source_id=sitemap_id,
        mode=mode,
        queued=False,
        status=sync_run.status,
        run=SitemapSyncRunRead.model_validate(sync_run),
    )


@router.post("/sitemaps/{sitemap_id}/ingest", response_model=SitemapSyncActionOut)
async def start_sitemap_full_ingestion(
    sitemap_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    payload: Optional[SitemapSyncTriggerRequest] = Body(default=None),
    _actor: Optional[User] = Depends(require_user_or_crawl_token),
    db: AsyncSession = Depends(get_db),
) -> SitemapSyncActionOut:
    """Trigger initial or full XML sitemap ingestion."""
    return await _handle_sitemap_sync_action(sitemap_id, "full", payload, background_tasks, db)


@router.post("/sitemaps/{sitemap_id}/sync", response_model=SitemapSyncActionOut)
async def trigger_sitemap_incremental_sync(
    sitemap_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    payload: Optional[SitemapSyncTriggerRequest] = Body(default=None),
    _actor: Optional[User] = Depends(require_user_or_crawl_token),
    db: AsyncSession = Depends(get_db),
) -> SitemapSyncActionOut:
    """Trigger incremental synchronization for new, changed, or removed sitemap articles."""
    return await _handle_sitemap_sync_action(sitemap_id, "incremental", payload, background_tasks, db)


@router.post("/sitemaps/{sitemap_id}/retry-failed", response_model=SitemapSyncActionOut)
async def retry_failed_sitemap_articles(
    sitemap_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    payload: Optional[SitemapSyncTriggerRequest] = Body(default=None),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SitemapSyncActionOut:
    """Retry previously failed article URLs for a sitemap source."""
    return await _handle_sitemap_sync_action(sitemap_id, "retry_failed", payload, background_tasks, db)


@router.post("/sitemaps/{sitemap_id}/pause", response_model=SitemapSourceRead)
async def pause_sitemap_source(
    sitemap_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SitemapSourceRead:
    """Pause scheduled and manual synchronizations for a sitemap source."""
    service = SitemapSyncService()
    sitemap = await service.pause_source(db, sitemap_id)
    return SitemapSourceRead.model_validate(sitemap)


@router.post("/sitemaps/{sitemap_id}/resume", response_model=SitemapSourceRead)
async def resume_sitemap_source(
    sitemap_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SitemapSourceRead:
    """Resume a paused sitemap source."""
    service = SitemapSyncService()
    sitemap = await service.resume_source(db, sitemap_id)
    return SitemapSourceRead.model_validate(sitemap)


@router.get("/sitemaps/{sitemap_id}/articles", response_model=list[SitemapArticleRead])
async def list_sitemap_articles(
    sitemap_id: uuid.UUID,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    active_only: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SitemapArticleRead]:
    """List discovered/indexed/failed/inactive sitemap articles for inspection."""
    parent = await db.execute(select(SitemapSource.id).where(SitemapSource.id == sitemap_id))
    if parent.scalar_one_or_none() is None:
        raise NotFoundError(f"Sitemap source '{sitemap_id}' not found")

    stmt = (
        select(SitemapArticle)
        .where(SitemapArticle.sitemap_source_id == sitemap_id)
        .order_by(SitemapArticle.updated_at.desc())
        .offset(offset)
        .limit(limit)
    )
    if status_filter:
        stmt = stmt.where(SitemapArticle.status == status_filter)
    if active_only is not None:
        stmt = stmt.where(SitemapArticle.is_active.is_(active_only))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            SitemapArticle.title.ilike(pattern) | SitemapArticle.article_url.ilike(pattern)
        )
    res = await db.execute(stmt)
    return [SitemapArticleRead.model_validate(row) for row in res.scalars().all()]


@router.get("/sitemaps/{sitemap_id}/logs", response_model=list[SitemapSyncRunRead])
async def list_sitemap_sync_logs(
    sitemap_id: uuid.UUID,
    limit: int = Query(default=25, ge=1, le=100),
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[SitemapSyncRunRead]:
    """Return chronological synchronization run history and per-run event logs."""
    parent = await db.execute(select(SitemapSource.id).where(SitemapSource.id == sitemap_id))
    if parent.scalar_one_or_none() is None:
        raise NotFoundError(f"Sitemap source '{sitemap_id}' not found")

    res = await db.execute(
        select(SitemapSyncRun)
        .where(SitemapSyncRun.sitemap_source_id == sitemap_id)
        .order_by(SitemapSyncRun.started_at.desc())
        .limit(limit)
    )
    return [SitemapSyncRunRead.model_validate(row) for row in res.scalars().all()]


@router.delete("/sitemaps/{sitemap_id}")
async def delete_sitemap_source(
    sitemap_id: uuid.UUID,
    _current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Delete a SitemapSource registration (preserving indexed Sources unless deleted individually)."""
    res = await db.execute(select(SitemapSource).where(SitemapSource.id == sitemap_id))
    sitemap = res.scalar_one_or_none()
    if sitemap is None:
        raise NotFoundError(f"Sitemap source '{sitemap_id}' not found")
    await db.delete(sitemap)
    await db.commit()
    return {"deleted": True, "id": str(sitemap_id)}
