"""Ingestion pipeline orchestrating uploads, web/sitemap crawls, dedup, and job tracking."""

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.core.security import ALLOWED_UPLOAD_EXTENSIONS, validate_upload_file
from app.models.collection import Collection
from app.models.knowledge import DocumentChunk, DocumentPage, IngestionJob, Source
from app.services.ai.provider_router import AIProviderRouter, ai_router as default_ai_router
from app.services.knowledge.crawler import CrawledDocument, WebCrawler, validate_crawl_url
from app.services.knowledge.embedder import LocalEmbedder, get_embedder
from app.services.knowledge.parser import ParsedDocument, chunk_pages, parse_document

logger = get_logger(__name__)

KNOWLEDGE_UPLOAD_EXTENSIONS: frozenset[str] = ALLOWED_UPLOAD_EXTENSIONS | {".html", ".htm"}


async def resolve_collection_id(
    db: AsyncSession,
    collection_id: Optional[uuid.UUID],
    *,
    organization_id: Optional[uuid.UUID] = None,
) -> uuid.UUID:
    """Validate collection_id or fall back to the default collection (creating one if absent)."""
    if collection_id is not None:
        stmt = select(Collection).where(Collection.id == collection_id)
        if organization_id is not None:
            stmt = stmt.where(Collection.organization_id == organization_id)
        res = await db.execute(stmt)
        coll = res.scalar_one_or_none()
        if coll is None:
            raise NotFoundError(f"Collection '{collection_id}' not found")
        return coll.id

    default_stmt = select(Collection).where(Collection.is_default.is_(True))
    if organization_id is not None:
        default_stmt = default_stmt.where(Collection.organization_id == organization_id)
    res = await db.execute(default_stmt)
    default_coll = res.scalar_one_or_none()
    if default_coll is not None:
        return default_coll.id

    any_stmt = select(Collection).limit(1)
    if organization_id is not None:
        any_stmt = select(Collection).where(Collection.organization_id == organization_id).limit(1)
    res_any = await db.execute(any_stmt)
    existing = res_any.scalar_one_or_none()
    if existing is not None:
        return existing.id

    created = Collection(
        name="Default Knowledge Base",
        description="Primary consulting knowledge repository",
        organization_id=organization_id,
        is_default=True,
    )
    db.add(created)
    await db.flush()
    return created.id


def _save_source_bytes(source_id: uuid.UUID, filename: str, content_bytes: bytes) -> Path:
    """Persist uploaded raw bytes under configured storage directory."""
    target_dir = settings.storage_path / "knowledge" / str(source_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / filename
    target_path.write_bytes(content_bytes)
    return target_path


class IngestionPipeline:
    """Coordinates parsing, deduplication, chunking, embedding, and IngestionJob tracking."""

    def __init__(
        self,
        *,
        embedder: Optional[LocalEmbedder] = None,
        ai_router: Optional[AIProviderRouter] = None,
        crawler: Optional[WebCrawler] = None,
        chunk_size: int = 1000,
        chunk_overlap: int = 150,
    ) -> None:
        self.embedder = embedder or get_embedder()
        self.ai_router = ai_router or default_ai_router
        self.crawler = crawler
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    async def _persist_parsed_document(
        self,
        db: AsyncSession,
        *,
        source: Source,
        job: IngestionJob,
        parsed: ParsedDocument,
    ) -> tuple[int, int]:
        """Store DocumentPages and embedded DocumentChunks for a parsed document."""
        page_rows: list[DocumentPage] = []
        for parsed_page in parsed.pages:
            db_page = DocumentPage(
                source_id=source.id,
                page_number=parsed_page.page_number,
                title=parsed_page.title,
                raw_text=parsed_page.raw_text,
                cleaned_text=parsed_page.cleaned_text,
                char_count=parsed_page.char_count,
                metadata_json=dict(parsed_page.metadata),
            )
            db.add(db_page)
            page_rows.append(db_page)

        await db.flush()
        for parsed_page, db_page in zip(parsed.pages, page_rows):
            parsed_page.page_id = db_page.id

        job.completed_steps = max(job.completed_steps, 2)

        text_chunks = chunk_pages(
            parsed.pages,
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
        )
        job.completed_steps = max(job.completed_steps, 3)

        if text_chunks:
            vectors = await self.embedder.aembed_texts([c.content for c in text_chunks])
            for chunk, vec in zip(text_chunks, vectors):
                db_chunk = DocumentChunk(
                    source_id=source.id,
                    page_id=chunk.page_id,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    token_count=chunk.token_count,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                    embedding=vec,
                    embedding_model=self.embedder.model_name,
                    search_tsv=func.to_tsvector("english", chunk.content),
                    metadata_json=dict(chunk.metadata),
                )
                db.add(db_chunk)

        job.completed_steps = job.total_steps
        return len(page_rows), len(text_chunks)

    async def ingest_file(
        self,
        db: AsyncSession,
        *,
        filename: str,
        content_bytes: bytes,
        collection_id: Optional[uuid.UUID] = None,
        organization_id: Optional[uuid.UUID] = None,
        title: Optional[str] = None,
        mime_type: Optional[str] = None,
    ) -> dict[str, Any]:
        """Validate, deduplicate, parse, chunk, and embed an uploaded file."""
        safe_name = validate_upload_file(
            filename,
            len(content_bytes),
            allowed_extensions=KNOWLEDGE_UPLOAD_EXTENSIONS,
        )
        target_collection_id = await resolve_collection_id(
            db, collection_id, organization_id=organization_id
        )
        checksum = hashlib.sha256(content_bytes).hexdigest()
        now = datetime.now(timezone.utc)

        # Duplicate checksum check within the target collection
        dup_stmt = (
            select(Source)
            .where(
                Source.collection_id == target_collection_id,
                Source.checksum == checksum,
                Source.status == "ready",
            )
            .limit(1)
        )
        dup_res = await db.execute(dup_stmt)
        duplicate_source = dup_res.scalar_one_or_none()

        if duplicate_source is not None:
            skip_job = IngestionJob(
                source_id=duplicate_source.id,
                job_type="file_upload",
                status="skipped",
                total_steps=4,
                completed_steps=4,
                started_at=now,
                finished_at=now,
            )
            db.add(skip_job)
            await db.commit()
            await db.refresh(duplicate_source)
            await db.refresh(skip_job)
            return {
                "source": duplicate_source,
                "job": skip_job,
                "skipped_duplicate": True,
            }

        ext = Path(safe_name).suffix.lower().lstrip(".") or "text"
        source = Source(
            collection_id=target_collection_id,
            organization_id=organization_id,
            title=(title or Path(safe_name).stem or safe_name).strip(),
            source_type=ext if ext in {"pdf", "docx", "csv", "txt", "md"} else "file",
            original_filename=safe_name,
            mime_type=mime_type,
            file_size_bytes=len(content_bytes),
            checksum=checksum,
            status="processing",
        )
        db.add(source)
        await db.flush()

        job = IngestionJob(
            source_id=source.id,
            job_type="file_upload",
            status="running",
            total_steps=4,
            completed_steps=0,
            started_at=now,
        )
        db.add(job)
        await db.flush()

        try:
            saved_path = _save_source_bytes(source.id, safe_name, content_bytes)
            source.storage_path = str(saved_path)
            job.completed_steps = 1

            parsed = await parse_document(
                content_bytes,
                filename=safe_name,
                mime_type=mime_type,
                title=title,
                ai_router=self.ai_router,
            )
            source.source_type = parsed.source_type
            source.mime_type = parsed.mime_type
            source.title = title or parsed.title

            page_count, chunk_count = await self._persist_parsed_document(
                db, source=source, job=job, parsed=parsed
            )

            source.page_count = page_count
            source.chunk_count = chunk_count
            source.status = "ready"
            source.last_synced_at = datetime.now(timezone.utc)
            job.status = "completed"
            job.finished_at = datetime.now(timezone.utc)

            await db.commit()
            await db.refresh(source)
            await db.refresh(job)
            return {"source": source, "job": job, "skipped_duplicate": False}
        except Exception as exc:
            source.status = "failed"
            source.error_message = str(exc)
            job.status = "failed"
            job.error_message = str(exc)
            job.finished_at = datetime.now(timezone.utc)
            await db.commit()
            raise

    async def ingest_crawled_document(
        self,
        db: AsyncSession,
        *,
        doc: CrawledDocument,
        collection_id: uuid.UUID,
        title_override: Optional[str] = None,
    ) -> tuple[Source, IngestionJob]:
        """Persist and index a single CrawledDocument."""
        now = datetime.now(timezone.utc)
        source = Source(
            collection_id=collection_id,
            organization_id=None,
            title=title_override or doc.title or doc.final_url,
            source_type="web",
            source_url=doc.final_url,
            mime_type=doc.content_type,
            file_size_bytes=len(doc.raw_bytes),
            checksum=doc.sha256,
            status="processing",
            metadata_json={
                "seed_url": doc.url,
                "depth": doc.depth,
                "etag": doc.etag,
                "last_modified": doc.last_modified,
            },
        )
        db.add(source)
        await db.flush()

        job = IngestionJob(
            source_id=source.id,
            job_type="web_crawl",
            status="running",
            total_steps=4,
            completed_steps=1,
            started_at=now,
        )
        db.add(job)
        await db.flush()

        try:
            inferred_name = "page.html" if doc.html is not None else "page.txt"
            parsed = await parse_document(
                doc.raw_bytes,
                filename=inferred_name,
                mime_type=doc.content_type,
                title=title_override or doc.title or doc.final_url,
                ai_router=self.ai_router,
            )
            page_count, chunk_count = await self._persist_parsed_document(
                db, source=source, job=job, parsed=parsed
            )
            source.page_count = page_count
            source.chunk_count = chunk_count
            source.status = "ready"
            source.last_synced_at = datetime.now(timezone.utc)
            job.status = "completed"
            job.finished_at = datetime.now(timezone.utc)
            return source, job
        except Exception as exc:
            source.status = "failed"
            source.error_message = str(exc)
            job.status = "failed"
            job.error_message = str(exc)
            job.finished_at = datetime.now(timezone.utc)
            raise

    async def ingest_url(
        self,
        db: AsyncSession,
        *,
        source_url: str,
        collection_id: Optional[uuid.UUID] = None,
        organization_id: Optional[uuid.UUID] = None,
        title: Optional[str] = None,
        max_depth: int = 1,
        max_pages: int = 15,
        include_sitemap: bool = True,
        resolve_dns: bool = True,
    ) -> dict[str, Any]:
        """Crawl a URL or XML sitemap with SSRF guardrails and ingest all new pages."""
        validate_crawl_url(source_url, resolve_dns=resolve_dns)
        target_collection_id = await resolve_collection_id(
            db, collection_id, organization_id=organization_id
        )

        # Fetch known checksums and ETags for incremental skip
        existing_res = await db.execute(
            select(Source).where(
                Source.collection_id == target_collection_id,
                Source.status == "ready",
            )
        )
        existing_sources = list(existing_res.scalars().all())
        known_checksums = {s.checksum for s in existing_sources if s.checksum}
        known_etags = {
            s.source_url: s.metadata_json.get("etag")
            for s in existing_sources
            if s.source_url and isinstance(s.metadata_json, dict) and s.metadata_json.get("etag")
        }

        crawler = self.crawler or WebCrawler(
            max_depth=max_depth,
            max_pages=max_pages,
            resolve_dns=resolve_dns,
        )
        crawl_res = await crawler.crawl(
            source_url,
            known_checksums=known_checksums,
            known_etags=known_etags,
            include_sitemap=include_sitemap,
        )

        ingested_sources: list[Source] = []
        jobs: list[IngestionJob] = []
        for idx, doc in enumerate(crawl_res.documents):
            title_override = title if idx == 0 and len(crawl_res.documents) == 1 else None
            src, job = await self.ingest_crawled_document(
                db,
                doc=doc,
                collection_id=target_collection_id,
                title_override=title_override,
            )
            ingested_sources.append(src)
            jobs.append(job)

        # Record a failed source/job if crawl discovered failures and ingested nothing
        if not ingested_sources and crawl_res.failed_urls:
            now = datetime.now(timezone.utc)
            err_msg = "; ".join(f"{f.url}: {f.error}" for f in crawl_res.failed_urls[:3])
            failed_source = Source(
                collection_id=target_collection_id,
                title=title or source_url,
                source_type="web",
                source_url=source_url,
                status="failed",
                error_message=err_msg,
            )
            db.add(failed_source)
            await db.flush()
            failed_job = IngestionJob(
                source_id=failed_source.id,
                job_type="web_crawl",
                status="failed",
                total_steps=4,
                completed_steps=0,
                error_message=err_msg,
                started_at=now,
                finished_at=now,
            )
            db.add(failed_job)
            jobs.append(failed_job)

        await db.commit()
        for src in ingested_sources:
            await db.refresh(src)
        for job in jobs:
            await db.refresh(job)

        return {
            "sources": ingested_sources,
            "jobs": jobs,
            "skipped_urls": crawl_res.skipped_urls,
            "failed_urls": [
                {"url": f.url, "error": f.error, "status_code": f.status_code, "attempts": f.attempts}
                for f in crawl_res.failed_urls
            ],
            "discovered_count": crawl_res.discovered_count,
        }

    async def run_batch_ingestion(
        self,
        db: AsyncSession,
        *,
        collection_id: Optional[uuid.UUID] = None,
        source_ids: Optional[list[uuid.UUID]] = None,
        resolve_dns: bool = True,
    ) -> dict[str, Any]:
        """Re-sync web/sitemap sources incrementally and track IngestionJob statuses."""
        stmt = select(Source).where(Source.source_url.is_not(None), Source.is_active.is_(True))
        if collection_id is not None:
            stmt = stmt.where(Source.collection_id == collection_id)
        if source_ids:
            stmt = stmt.where(Source.id.in_(source_ids))
        stmt = stmt.order_by(Source.created_at.asc())

        res = await db.execute(stmt)
        target_sources = [
            src for src in res.scalars().all()
            if "sitemap_source_id" not in (src.metadata_json or {})
        ]

        processed = 0
        skipped = 0
        failed = 0
        jobs: list[IngestionJob] = []
        sitemap_runs: list[dict[str, Any]] = []

        for src in target_sources:
            if not src.source_url:
                continue
            try:
                outcome = await self.ingest_url(
                    db,
                    source_url=src.source_url,
                    collection_id=src.collection_id,
                    title=src.title,
                    max_depth=0,
                    max_pages=5,
                    include_sitemap=False,
                    resolve_dns=resolve_dns,
                )
                jobs.extend(outcome["jobs"])
                if outcome["sources"]:
                    processed += len(outcome["sources"])
                elif outcome["skipped_urls"]:
                    skipped += len(outcome["skipped_urls"])
                if outcome["failed_urls"]:
                    failed += len(outcome["failed_urls"])
            except Exception as exc:
                logger.warning("Scheduled ingestion failed for source %s: %s", src.id, exc)
                failed += 1

        if not source_ids:
            from app.models.knowledge import SitemapSource
            from app.services.knowledge.sitemap_sync import SitemapSyncService

            sm_stmt = select(SitemapSource).where(
                SitemapSource.is_active.is_(True),
                SitemapSource.status != "paused",
            )
            if collection_id is not None:
                sm_stmt = sm_stmt.where(SitemapSource.collection_id == collection_id)
            sm_res = await db.execute(sm_stmt.order_by(SitemapSource.created_at.asc()))
            sitemaps = list(sm_res.scalars().all())
            sync_svc = SitemapSyncService(embedder=self.embedder, ai_router=self.ai_router)
            for sm in sitemaps:
                try:
                    sync_run = await sync_svc.run_sync(db, sm.id, mode="incremental")
                    synced_count = sync_run.new_articles + sync_run.updated_articles
                    sitemap_runs.append(
                        {
                            "sitemap_source_id": str(sm.id),
                            "name": sm.name,
                            "status": sync_run.status,
                            "processed": synced_count,
                            "unchanged": sync_run.unchanged_articles,
                            "deactivated": sync_run.deactivated_articles,
                            "failed": sync_run.failed_articles,
                        }
                    )
                    processed += synced_count
                    skipped += sync_run.unchanged_articles
                    failed += sync_run.failed_articles
                except Exception as exc:
                    logger.warning("Scheduled sitemap sync failed for %s: %s", sm.id, exc)
                    failed += 1

        return {
            "targeted_sources": len(target_sources) + len(sitemap_runs),
            "processed_sources": processed,
            "skipped_sources": skipped,
            "failed_sources": failed,
            "jobs": jobs,
            "sitemap_runs": sitemap_runs,
        }


async def ingest_uploaded_file(
    db: AsyncSession,
    *,
    filename: str,
    content_bytes: bytes,
    collection_id: Optional[uuid.UUID] = None,
    organization_id: Optional[uuid.UUID] = None,
    title: Optional[str] = None,
    mime_type: Optional[str] = None,
    embedder: Optional[LocalEmbedder] = None,
    ai_router: Optional[AIProviderRouter] = None,
) -> dict[str, Any]:
    """Convenience entrypoint to ingest an uploaded file."""
    pipeline = IngestionPipeline(embedder=embedder, ai_router=ai_router)
    return await pipeline.ingest_file(
        db,
        filename=filename,
        content_bytes=content_bytes,
        collection_id=collection_id,
        organization_id=organization_id,
        title=title,
        mime_type=mime_type,
    )


async def ingest_url(
    db: AsyncSession,
    *,
    source_url: str,
    collection_id: Optional[uuid.UUID] = None,
    organization_id: Optional[uuid.UUID] = None,
    title: Optional[str] = None,
    max_depth: int = 1,
    max_pages: int = 15,
    include_sitemap: bool = True,
    resolve_dns: bool = True,
    crawler: Optional[WebCrawler] = None,
    embedder: Optional[LocalEmbedder] = None,
    ai_router: Optional[AIProviderRouter] = None,
) -> dict[str, Any]:
    """Convenience entrypoint to crawl and ingest a URL or sitemap."""
    pipeline = IngestionPipeline(embedder=embedder, ai_router=ai_router, crawler=crawler)
    return await pipeline.ingest_url(
        db,
        source_url=source_url,
        collection_id=collection_id,
        organization_id=organization_id,
        title=title,
        max_depth=max_depth,
        max_pages=max_pages,
        include_sitemap=include_sitemap,
        resolve_dns=resolve_dns,
    )


async def run_scheduled_ingestion(
    db: AsyncSession,
    *,
    collection_id: Optional[uuid.UUID] = None,
    source_ids: Optional[list[uuid.UUID]] = None,
    resolve_dns: bool = True,
    crawler: Optional[WebCrawler] = None,
    embedder: Optional[LocalEmbedder] = None,
    ai_router: Optional[AIProviderRouter] = None,
) -> dict[str, Any]:
    """Convenience entrypoint for scheduled/manual batch ingestion runs."""
    pipeline = IngestionPipeline(embedder=embedder, ai_router=ai_router, crawler=crawler)
    return await pipeline.run_batch_ingestion(
        db,
        collection_id=collection_id,
        source_ids=source_ids,
        resolve_dns=resolve_dns,
    )
