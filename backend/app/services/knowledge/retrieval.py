"""Hybrid retrieval combining pgvector cosine similarity and PostgreSQL tsvector via RRF."""

import uuid
from dataclasses import dataclass, field
from typing import Any, Optional, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.models.knowledge import DocumentChunk, DocumentPage, Source
from app.services.knowledge.embedder import LocalEmbedder, get_embedder

logger = get_logger(__name__)


@dataclass
class RetrievedEvidence:
    """Public grounded evidence record returned by Knowledge Brain hybrid retrieval."""

    chunk_id: uuid.UUID
    source_id: uuid.UUID
    source_title: str
    source_type: str
    source_url: Optional[str] = None
    collection_id: Optional[uuid.UUID] = None
    page_id: Optional[uuid.UUID] = None
    page_number: Optional[int] = None
    chunk_index: int = 0
    content: str = ""
    char_start: int = 0
    char_end: int = 0
    vector_score: Optional[float] = None
    keyword_score: Optional[float] = None
    rrf_score: float = 0.0
    vector_rank: Optional[int] = None
    keyword_rank: Optional[int] = None
    section_heading: Optional[str] = None
    lastmod: Optional[str] = None
    metadata_json: dict[str, Any] = field(default_factory=dict)

    @property
    def score(self) -> float:
        """Alias for combined RRF relevance score."""
        return self.rrf_score


def reciprocal_rank_fusion(
    vector_hits: Sequence[RetrievedEvidence],
    keyword_hits: Sequence[RetrievedEvidence],
    *,
    k: int = 60,
    top_k: int = 6,
) -> list[RetrievedEvidence]:
    """Merge ranked vector and keyword result lists using Reciprocal Rank Fusion (RRF)."""
    if k <= 0:
        raise ValueError("RRF constant k must be positive")
    if top_k <= 0:
        return []

    fused: dict[uuid.UUID, RetrievedEvidence] = {}

    for rank, item in enumerate(vector_hits, start=1):
        entry = fused.get(item.chunk_id)
        if entry is None:
            entry = RetrievedEvidence(
                chunk_id=item.chunk_id,
                source_id=item.source_id,
                source_title=item.source_title,
                source_type=item.source_type,
                source_url=item.source_url,
                collection_id=item.collection_id,
                page_id=item.page_id,
                page_number=item.page_number,
                chunk_index=item.chunk_index,
                content=item.content,
                char_start=item.char_start,
                char_end=item.char_end,
                vector_score=item.vector_score,
                keyword_score=item.keyword_score,
                section_heading=item.section_heading,
                lastmod=item.lastmod,
                metadata_json=dict(item.metadata_json),
            )
            fused[item.chunk_id] = entry
        entry.vector_rank = rank
        if item.vector_score is not None:
            entry.vector_score = item.vector_score
        entry.rrf_score += 1.0 / (k + rank)

    for rank, item in enumerate(keyword_hits, start=1):
        entry = fused.get(item.chunk_id)
        if entry is None:
            entry = RetrievedEvidence(
                chunk_id=item.chunk_id,
                source_id=item.source_id,
                source_title=item.source_title,
                source_type=item.source_type,
                source_url=item.source_url,
                collection_id=item.collection_id,
                page_id=item.page_id,
                page_number=item.page_number,
                chunk_index=item.chunk_index,
                content=item.content,
                char_start=item.char_start,
                char_end=item.char_end,
                vector_score=item.vector_score,
                keyword_score=item.keyword_score,
                section_heading=item.section_heading,
                lastmod=item.lastmod,
                metadata_json=dict(item.metadata_json),
            )
            fused[item.chunk_id] = entry
        entry.keyword_rank = rank
        if item.keyword_score is not None:
            entry.keyword_score = item.keyword_score
        entry.rrf_score += 1.0 / (k + rank)

    ordered = sorted(
        fused.values(),
        key=lambda ev: (
            ev.rrf_score,
            ev.vector_score if ev.vector_score is not None else -1.0,
            ev.keyword_score if ev.keyword_score is not None else -1.0,
            -ev.chunk_index,
        ),
        reverse=True,
    )
    return ordered[:top_k]


def _apply_metadata_boost(query: str, results: list[RetrievedEvidence], top_k: int) -> list[RetrievedEvidence]:
    """Boost chunks whose article title or section heading matches key query terms."""
    terms = [tok for tok in (query or "").lower().replace("-", " ").split() if len(tok) >= 3]
    if not terms or not results:
        return results[:top_k]

    unique_terms = set(terms)
    for item in results:
        haystack = f"{item.source_title or ''} {item.section_heading or ''}".lower()
        if not haystack.strip():
            continue
        matches = sum(1 for t in unique_terms if t in haystack)
        if matches > 0:
            item.rrf_score += min(0.012, (matches / max(len(unique_terms), 1)) * 0.01)

    ordered = sorted(
        results,
        key=lambda ev: (
            ev.rrf_score,
            ev.vector_score if ev.vector_score is not None else -1.0,
            ev.keyword_score if ev.keyword_score is not None else -1.0,
            -ev.chunk_index,
        ),
        reverse=True,
    )
    return ordered[:top_k]


def _row_to_evidence(row: Any, *, vector_score: Optional[float] = None, keyword_score: Optional[float] = None) -> RetrievedEvidence:
    """Map SQLAlchemy tuple row into RetrievedEvidence."""
    chunk: DocumentChunk = row[0]
    page_number = row[1]
    source_title = row[2]
    source_type = row[3]
    source_url = row[4]
    collection_id = row[5]
    meta = dict(chunk.metadata_json or {})
    return RetrievedEvidence(
        chunk_id=chunk.id,
        source_id=chunk.source_id,
        source_title=source_title,
        source_type=source_type,
        source_url=source_url,
        collection_id=collection_id,
        page_id=chunk.page_id,
        page_number=page_number,
        chunk_index=chunk.chunk_index,
        content=chunk.content,
        char_start=chunk.char_start,
        char_end=chunk.char_end,
        vector_score=float(vector_score) if vector_score is not None else None,
        keyword_score=float(keyword_score) if keyword_score is not None else None,
        section_heading=meta.get("section_heading"),
        lastmod=meta.get("lastmod"),
        metadata_json=meta,
    )


async def retrieve_evidence(
    db: AsyncSession,
    query: str,
    source_ids: list[uuid.UUID] | None = None,
    collection_id: uuid.UUID | None = None,
    top_k: int = 6,
    *,
    organization_id: uuid.UUID | None = None,
    embedder: Optional[LocalEmbedder] = None,
    rrf_k: int = 60,
    candidate_limit: Optional[int] = None,
) -> list[RetrievedEvidence]:
    """Run hybrid pgvector + PostgreSQL tsvector retrieval merged via Reciprocal Rank Fusion."""
    cleaned_query = (query or "").strip()
    if not cleaned_query or top_k <= 0:
        return []
    if source_ids is not None and len(source_ids) == 0:
        return []

    active_embedder = embedder or get_embedder()
    fetch_limit = candidate_limit or max(top_k * 4, 20)

    # 1. Semantic pgvector cosine similarity (<=>)
    query_vector = await active_embedder.aembed_query(cleaned_query)
    cosine_dist = DocumentChunk.embedding.cosine_distance(query_vector)
    vec_similarity = (1.0 - cosine_dist).label("vector_score")

    vec_stmt = (
        select(
            DocumentChunk,
            DocumentPage.page_number,
            Source.title,
            Source.source_type,
            Source.source_url,
            Source.collection_id,
            vec_similarity,
        )
        .join(Source, DocumentChunk.source_id == Source.id)
        .outerjoin(DocumentPage, DocumentChunk.page_id == DocumentPage.id)
        .where(Source.is_active.is_(True))
        .where(DocumentChunk.embedding.is_not(None))
    )
    if source_ids is not None:
        vec_stmt = vec_stmt.where(DocumentChunk.source_id.in_(source_ids))
    if collection_id is not None:
        vec_stmt = vec_stmt.where(Source.collection_id == collection_id)
    if organization_id is not None:
        vec_stmt = vec_stmt.where(Source.organization_id == organization_id)

    vec_stmt = vec_stmt.order_by(cosine_dist.asc()).limit(fetch_limit)

    vector_hits: list[RetrievedEvidence] = []
    vec_res = await db.execute(vec_stmt)
    for row in vec_res.all():
        vector_hits.append(_row_to_evidence(row, vector_score=row[6]))

    # 2. Lexical PostgreSQL tsvector search (websearch_to_tsquery + ts_rank_cd)
    tsq = func.websearch_to_tsquery("english", cleaned_query)
    ts_rank = func.ts_rank_cd(DocumentChunk.search_tsv, tsq).label("keyword_score")

    kw_stmt = (
        select(
            DocumentChunk,
            DocumentPage.page_number,
            Source.title,
            Source.source_type,
            Source.source_url,
            Source.collection_id,
            ts_rank,
        )
        .join(Source, DocumentChunk.source_id == Source.id)
        .outerjoin(DocumentPage, DocumentChunk.page_id == DocumentPage.id)
        .where(Source.is_active.is_(True))
        .where(DocumentChunk.search_tsv.is_not(None))
        .where(DocumentChunk.search_tsv.op("@@")(tsq))
    )
    if source_ids is not None:
        kw_stmt = kw_stmt.where(DocumentChunk.source_id.in_(source_ids))
    if collection_id is not None:
        kw_stmt = kw_stmt.where(Source.collection_id == collection_id)
    if organization_id is not None:
        kw_stmt = kw_stmt.where(Source.organization_id == organization_id)

    kw_stmt = kw_stmt.order_by(ts_rank.desc()).limit(fetch_limit)

    keyword_hits: list[RetrievedEvidence] = []
    try:
        kw_res = await db.execute(kw_stmt)
        for row in kw_res.all():
            keyword_hits.append(_row_to_evidence(row, keyword_score=row[6]))
    except Exception as exc:
        logger.warning("Full-text keyword search skipped due to query error: %s", exc)

    merged = reciprocal_rank_fusion(vector_hits, keyword_hits, k=rrf_k, top_k=max(top_k * 2, top_k))
    return _apply_metadata_boost(cleaned_query, merged, top_k)
