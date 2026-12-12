"""Incremental sitemap synchronization service for Knowledge Brain sources (e.g., Brilliant Directories)."""

import hashlib
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.errors import NotFoundError, ValidationError
from app.core.logging import get_logger
from app.models.knowledge import (
    DocumentChunk,
    DocumentPage,
    SitemapArticle,
    SitemapSource,
    SitemapSyncRun,
    Source,
)
from app.schemas.knowledge import SitemapSourceCreate
from app.services.knowledge.crawler import (
    CrawledDocument,
    FailedCrawlItem,
    SitemapEntry,
    WebCrawler,
    extract_article_id_from_url,
    normalize_url,
    validate_crawl_url,
)
from app.services.knowledge.embedder import LocalEmbedder, get_embedder
from app.services.knowledge.ingestion import resolve_collection_id
from app.services.knowledge.parser import chunk_structured_markdown, extract_article_markdown

logger = get_logger(__name__)


async def _refresh_sitemap_counters(db: AsyncSession, sitemap: SitemapSource) -> None:
    """Recompute exact SitemapSource aggregate counts directly from PostgreSQL rows."""
    ingested_res = await db.execute(
        select(func.count(SitemapArticle.id)).where(
            SitemapArticle.sitemap_source_id == sitemap.id,
            SitemapArticle.status == "indexed",
            SitemapArticle.is_active.is_(True),
        )
    )
    failed_res = await db.execute(
        select(func.count(SitemapArticle.id)).where(
            SitemapArticle.sitemap_source_id == sitemap.id,
            SitemapArticle.status == "failed",
        )
    )
    inactive_res = await db.execute(
        select(func.count(SitemapArticle.id)).where(
            SitemapArticle.sitemap_source_id == sitemap.id,
            SitemapArticle.is_active.is_(False),
        )
    )
    chunks_res = await db.execute(
        select(func.coalesce(func.sum(SitemapArticle.chunk_count), 0)).where(
            SitemapArticle.sitemap_source_id == sitemap.id,
            SitemapArticle.is_active.is_(True),
        )
    )

    sitemap.ingested_count = int(ingested_res.scalar_one() or 0)
    sitemap.failed_count = int(failed_res.scalar_one() or 0)
    sitemap.inactive_count = int(inactive_res.scalar_one() or 0)
    sitemap.total_chunks = int(chunks_res.scalar_one() or 0)


class SitemapSyncService:
    """Coordinates sitemap discovery, Freshdesk article extraction, incremental sync, and retries."""

    def __init__(
        self,
        *,
        crawler: Optional[WebCrawler] = None,
        embedder: Optional[LocalEmbedder] = None,
        resolve_dns: bool = True,
    ) -> None:
        self._crawler = crawler
        self.embedder = embedder or get_embedder()
        self.resolve_dns = resolve_dns

    def _build_crawler(self, sitemap: Optional[SitemapSource] = None) -> WebCrawler:
        if self._crawler is not None:
            return self._crawler
        cfg = dict(sitemap.config_json or {}) if sitemap else {}
        concurrency = int(cfg.get("max_concurrency", 5))
        timeout_seconds = float(cfg.get("timeout_seconds", 15.0))
        return WebCrawler(
            concurrency=concurrency,
            max_depth=0,
            max_pages=5000,
            timeout_seconds=timeout_seconds,
            max_retries=2,
            respect_robots=True,
            resolve_dns=self.resolve_dns,
        )

    async def create_or_get_source(
        self,
        db: AsyncSession,
        payload: SitemapSourceCreate,
    ) -> SitemapSource:
        """Register a configurable sitemap source (e.g., Brilliant Directories Support)."""
        validated_url = normalize_url(
            validate_crawl_url(payload.sitemap_url, resolve_dns=self.resolve_dns)
        )
        existing_res = await db.execute(
            select(SitemapSource).where(SitemapSource.sitemap_url == validated_url)
        )
        existing = existing_res.scalar_one_or_none()
        if existing is not None:
            return existing

        collection_id = await resolve_collection_id(db, payload.collection_id)
        sitemap = SitemapSource(
            collection_id=collection_id,
            name=payload.name.strip(),
            sitemap_url=validated_url,
            source_type=payload.source_type,
            status="active",
            is_paused=False,
            connection_status="unknown",
            last_sync_status="idle",
            config_json={
                "articles_only": payload.articles_only,
                "max_concurrency": payload.max_concurrency,
                "chunk_size": payload.chunk_size,
                "chunk_overlap": payload.chunk_overlap,
            },
        )
        db.add(sitemap)
        await db.commit()
        await db.refresh(sitemap)
        return sitemap

    async def test_connection(
        self,
        db: AsyncSession,
        sitemap_source_id: uuid.UUID,
    ) -> dict[str, Any]:
        """Verify sitemap reachability, XML validity, robots.txt policy, and discovered URL counts."""
        sitemap = await self._get_sitemap_or_404(db, sitemap_source_id)
        crawler = self._build_crawler(sitemap)
        t0 = time.perf_counter()
        discovery = await crawler.discover_sitemap_entries(sitemap.sitemap_url)
        latency_ms = int((time.perf_counter() - t0) * 1000)

        sitemap.total_urls_discovered = len(discovery.entries)
        if discovery.reachable and discovery.xml_valid and discovery.robots_allowed:
            sitemap.connection_status = "connected"
            sitemap.last_error = None
        else:
            sitemap.connection_status = "error"
            sitemap.last_error = discovery.error or (
                "Blocked by robots.txt" if not discovery.robots_allowed else "Sitemap unreachable"
            )
        await db.commit()
        await db.refresh(sitemap)

        return {
            "sitemap_url": discovery.sitemap_url,
            "reachable": discovery.reachable,
            "robots_allowed": discovery.robots_allowed,
            "xml_valid": discovery.xml_valid,
            "total_urls_discovered": len(discovery.entries),
            "article_urls_discovered": len(discovery.article_entries),
            "nested_sitemaps_count": len(discovery.nested_sitemaps),
            "latency_ms": latency_ms,
            "error": sitemap.last_error,
        }

    async def pause_source(self, db: AsyncSession, sitemap_source_id: uuid.UUID) -> SitemapSource:
        sitemap = await self._get_sitemap_or_404(db, sitemap_source_id)
        sitemap.is_paused = True
        sitemap.status = "paused"
        await db.commit()
        await db.refresh(sitemap)
        return sitemap

    async def resume_source(self, db: AsyncSession, sitemap_source_id: uuid.UUID) -> SitemapSource:
        sitemap = await self._get_sitemap_or_404(db, sitemap_source_id)
        sitemap.is_paused = False
        sitemap.status = "active"
        await db.commit()
        await db.refresh(sitemap)
        return sitemap

    async def _get_sitemap_or_404(
        self,
        db: AsyncSession,
        sitemap_source_id: uuid.UUID,
    ) -> SitemapSource:
        res = await db.execute(select(SitemapSource).where(SitemapSource.id == sitemap_source_id))
        sitemap = res.scalar_one_or_none()
        if sitemap is None:
            raise NotFoundError(f"Sitemap source '{sitemap_source_id}' not found")
        return sitemap

    async def _upsert_article_content(
        self,
        db: AsyncSession,
        *,
        sitemap: SitemapSource,
        article_row: SitemapArticle,
        doc: CrawledDocument,
        lastmod: Optional[str],
        mode: str,
        chunk_size: int,
        chunk_overlap: int,
    ) -> str:
        """Extract clean Markdown, update Source/Pages/Chunks, and return 'new'|'updated'|'unchanged'."""
        now = datetime.now(timezone.utc)
        raw_html = doc.html or doc.text
        if doc.html is not None:
            extracted = extract_article_markdown(raw_html, doc.final_url, lastmod=lastmod or doc.last_modified)
            markdown_text = extracted.markdown_text
            article_title = extracted.title
            canonical_url = extracted.canonical_url
            article_id = extracted.article_id
            effective_lastmod = extracted.lastmod
        else:
            markdown_text = doc.text.strip()
            article_title = doc.title or article_row.title or doc.final_url
            canonical_url = doc.final_url
            article_id = extract_article_id_from_url(doc.final_url)
            effective_lastmod = lastmod or doc.last_modified

        content_hash = hashlib.sha256(markdown_text.encode("utf-8")).hexdigest()
        was_indexed = article_row.status == "indexed" and article_row.source_id is not None

        if (
            mode == "incremental"
            and was_indexed
            and article_row.is_active
            and article_row.content_hash == content_hash
        ):
            article_row.last_crawled_at = now
            article_row.lastmod = effective_lastmod or article_row.lastmod
            return "unchanged"

        # Reuse or create backing Source row so Knowledge Brain UI & citations resolve cleanly
        source: Optional[Source] = None
        if article_row.source_id is not None:
            src_res = await db.execute(select(Source).where(Source.id == article_row.source_id))
            source = src_res.scalar_one_or_none()

        is_new_source = source is None
        if source is None:
            source = Source(
                collection_id=sitemap.collection_id,
                title=article_title[:512],
                source_type="web",
                source_url=canonical_url or doc.final_url,
                mime_type=doc.content_type,
                file_size_bytes=len(markdown_text.encode("utf-8")),
                checksum=content_hash,
                status="processing",
                is_active=True,
                metadata_json={
                    "sitemap_source_id": str(sitemap.id),
                    "sitemap_name": sitemap.name,
                    "article_url": doc.final_url,
                    "canonical_url": canonical_url,
                    "article_id": article_id,
                    "lastmod": effective_lastmod,
                },
            )
            db.add(source)
            await db.flush()
        else:
            # Clear prior pages & chunks cleanly to avoid duplicate chunks on re-index
            await db.execute(delete(DocumentChunk).where(DocumentChunk.source_id == source.id))
            await db.execute(delete(DocumentPage).where(DocumentPage.source_id == source.id))
            await db.flush()
            source.title = article_title[:512]
            source.source_url = canonical_url or doc.final_url
            source.file_size_bytes = len(markdown_text.encode("utf-8"))
            source.checksum = content_hash
            source.status = "processing"
            source.is_active = True
            source.error_message = None
            source.metadata_json = {
                **dict(source.metadata_json or {}),
                "sitemap_source_id": str(sitemap.id),
                "sitemap_name": sitemap.name,
                "article_url": doc.final_url,
                "canonical_url": canonical_url,
                "article_id": article_id,
                "lastmod": effective_lastmod,
            }

        page = DocumentPage(
            source_id=source.id,
            page_number=1,
            title=article_title[:512],
            raw_text=markdown_text,
            cleaned_text=markdown_text,
            char_count=len(markdown_text),
            metadata_json={
                "article_url": doc.final_url,
                "canonical_url": canonical_url,
                "article_id": article_id,
                "lastmod": effective_lastmod,
                "structured_markdown": True,
            },
        )
        db.add(page)
        await db.flush()

        base_meta = {
            "source_id": str(source.id),
            "sitemap_source_id": str(sitemap.id),
            "article_title": article_title,
            "article_url": doc.final_url,
            "canonical_url": canonical_url,
            "article_id": article_id,
            "lastmod": effective_lastmod,
            "content_hash": content_hash,
            "ingested_at": now.isoformat(),
        }
        chunks = chunk_structured_markdown(
            markdown_text,
            page_number=1,
            page_id=page.id,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            base_metadata=base_meta,
        )
        if chunks:
            vectors = await self.embedder.aembed_texts([c.content for c in chunks])
            for ch, vec in zip(chunks, vectors):
                db.add(
                    DocumentChunk(
                        source_id=source.id,
                        page_id=page.id,
                        chunk_index=ch.chunk_index,
                        content=ch.content,
                        token_count=ch.token_count,
                        char_start=ch.char_start,
                        char_end=ch.char_end,
                        embedding=vec,
                        embedding_model=self.embedder.model_name,
                        search_tsv=func.to_tsvector("english", ch.content),
                        metadata_json=dict(ch.metadata),
                    )
                )

        source.page_count = 1
        source.chunk_count = len(chunks)
        source.status = "ready"
        source.is_active = True
        source.last_synced_at = now

        article_row.source_id = source.id
        article_row.canonical_url = canonical_url
        article_row.article_id = article_id
        article_row.title = article_title[:512]
        article_row.lastmod = effective_lastmod
        article_row.content_hash = content_hash
        article_row.status = "indexed"
        article_row.is_active = True
        article_row.chunk_count = len(chunks)
        article_row.error_message = None
        article_row.last_status_code = doc.status_code
        article_row.attempts = (article_row.attempts or 0) + 1
        article_row.last_crawled_at = now

        return "new" if is_new_source or not was_indexed else "updated"

    async def _deactivate_missing_article(
        self,
        db: AsyncSession,
        article_row: SitemapArticle,
    ) -> None:
        """Mark removed or 404/410 article inactive while preserving history."""
        article_row.is_active = False
        article_row.status = "inactive"
        if article_row.source_id is not None:
            src_res = await db.execute(select(Source).where(Source.id == article_row.source_id))
            source = src_res.scalar_one_or_none()
            if source is not None:
                source.is_active = False
                source.status = "inactive"

    async def run_sync(
        self,
        db: AsyncSession,
        sitemap_source_id: uuid.UUID,
        *,
        mode: str = "incremental",
        max_articles: Optional[int] = None,
    ) -> SitemapSyncRun:
        """Execute full, incremental, or retry_failed synchronization for a SitemapSource."""
        if mode not in {"full", "incremental", "retry_failed"}:
            raise ValidationError(f"Unsupported sync mode '{mode}'")

        sitemap = await self._get_sitemap_or_404(db, sitemap_source_id)
        if sitemap.is_paused:
            raise ValidationError(
                f"Sitemap source '{sitemap.name}' is paused. Resume it before starting a sync."
            )

        now = datetime.now(timezone.utc)
        cfg = dict(sitemap.config_json or {})
        articles_only = bool(cfg.get("articles_only", True))
        chunk_size = int(cfg.get("chunk_size", 1000))
        chunk_overlap = int(cfg.get("chunk_overlap", 150))

        sitemap.last_sync_status = "running"
        sitemap.last_error = None
        sync_run = SitemapSyncRun(
            sitemap_source_id=sitemap.id,
            run_type=mode,
            status="running",
            discovered_urls=0,
            new_articles=0,
            updated_articles=0,
            unchanged_articles=0,
            deactivated_articles=0,
            failed_articles=0,
            started_at=now,
            logs_json=[],
        )
        db.add(sync_run)
        await db.commit()
        await db.refresh(sync_run)

        logs: list[dict[str, Any]] = []
        crawler = self._build_crawler(sitemap)

        try:
            existing_res = await db.execute(
                select(SitemapArticle).where(SitemapArticle.sitemap_source_id == sitemap.id)
            )
            existing_by_url: dict[str, SitemapArticle] = {
                normalize_url(a.article_url): a for a in existing_res.scalars().all()
            }

            entries_to_crawl: list[SitemapEntry] = []
            entry_by_url: dict[str, SitemapEntry] = {}

            if mode == "retry_failed":
                failed_rows = [a for a in existing_by_url.values() if a.status == "failed"]
                if max_articles is not None:
                    failed_rows = failed_rows[:max_articles]
                sync_run.discovered_urls = len(failed_rows)
                for row in failed_rows:
                    entry = SitemapEntry(loc=row.article_url, lastmod=row.lastmod)
                    entries_to_crawl.append(entry)
                    entry_by_url[normalize_url(row.article_url)] = entry
                logs.append(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "level": "info",
                        "message": f"Retrying {len(entries_to_crawl)} failed articles.",
                    }
                )
            else:
                discovery = await crawler.discover_sitemap_entries(sitemap.sitemap_url)
                if not discovery.reachable or not discovery.xml_valid:
                    raise ValidationError(
                        discovery.error or f"Failed to fetch valid XML sitemap from {sitemap.sitemap_url}"
                    )
                if not discovery.robots_allowed:
                    raise ValidationError(f"robots.txt disallows crawling {sitemap.sitemap_url}")

                sitemap.connection_status = "connected"
                selected_entries = (
                    discovery.article_entries
                    if (articles_only and discovery.article_entries)
                    else discovery.entries
                )
                sitemap.total_urls_discovered = len(selected_entries)
                sync_run.discovered_urls = len(selected_entries)

                discovered_url_set = {normalize_url(e.loc) for e in selected_entries}

                # Deactivate articles removed from sitemap (only on complete sitemap scan)
                if max_articles is None:
                    for norm_url, row in existing_by_url.items():
                        if norm_url not in discovered_url_set and row.is_active:
                            await self._deactivate_missing_article(db, row)
                            sync_run.deactivated_articles += 1
                            logs.append(
                                {
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                    "level": "warning",
                                    "url": norm_url,
                                    "message": "Removed from sitemap; marked inactive.",
                                }
                            )

                target_pool = selected_entries[:max_articles] if max_articles else selected_entries
                for entry in target_pool:
                    norm_url = normalize_url(entry.loc)
                    entry_by_url[norm_url] = entry
                    existing = existing_by_url.get(norm_url)
                    if existing is None:
                        new_row = SitemapArticle(
                            sitemap_source_id=sitemap.id,
                            article_url=norm_url,
                            article_id=extract_article_id_from_url(norm_url),
                            title=norm_url.rsplit("/", 1)[-1].replace("-", " ").title()[:512],
                            lastmod=entry.lastmod,
                            status="pending",
                            is_active=True,
                            chunk_count=0,
                            attempts=0,
                        )
                        db.add(new_row)
                        existing_by_url[norm_url] = new_row
                        entries_to_crawl.append(entry)
                    elif mode == "full":
                        entries_to_crawl.append(entry)
                    elif (
                        existing.status != "indexed"
                        or not existing.is_active
                        or (entry.lastmod and existing.lastmod != entry.lastmod)
                    ):
                        entries_to_crawl.append(entry)
                    else:
                        sync_run.unchanged_articles += 1

                await db.flush()
                logs.append(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "level": "info",
                        "message": (
                            f"Discovered {len(selected_entries)} URLs; queued {len(entries_to_crawl)} "
                            f"for crawl ({sync_run.unchanged_articles} unchanged)."
                        ),
                    }
                )

            # Crawl and persist in bounded batches of 20 so progress is saved incrementally
            batch_size = 20
            for idx in range(0, len(entries_to_crawl), batch_size):
                batch_entries = entries_to_crawl[idx : idx + batch_size]
                batch_urls = [e.loc for e in batch_entries]
                docs, skipped_urls, failed_items = await crawler.fetch_article_batch(batch_urls)

                for skip_url in skipped_urls:
                    norm_skip = normalize_url(skip_url)
                    sync_run.unchanged_articles += 1
                    row = existing_by_url.get(norm_skip)
                    if row is not None:
                        row.last_crawled_at = datetime.now(timezone.utc)

                for doc in docs:
                    norm_doc_url = normalize_url(doc.url)
                    row = existing_by_url.get(norm_doc_url) or existing_by_url.get(
                        normalize_url(doc.final_url)
                    )
                    if row is None:
                        continue
                    entry_meta = entry_by_url.get(norm_doc_url)
                    outcome = await self._upsert_article_content(
                        db,
                        sitemap=sitemap,
                        article_row=row,
                        doc=doc,
                        lastmod=entry_meta.lastmod if entry_meta else None,
                        mode=mode,
                        chunk_size=chunk_size,
                        chunk_overlap=chunk_overlap,
                    )
                    if outcome == "new":
                        sync_run.new_articles += 1
                    elif outcome == "updated":
                        sync_run.updated_articles += 1
                    else:
                        sync_run.unchanged_articles += 1

                for fail in failed_items:
                    norm_fail = normalize_url(fail.url)
                    row = existing_by_url.get(norm_fail)
                    if row is not None:
                        if fail.status_code in {404, 410} and row.source_id is not None:
                            await self._deactivate_missing_article(db, row)
                            row.last_status_code = fail.status_code
                            row.error_message = fail.error
                            sync_run.deactivated_articles += 1
                        else:
                            row.status = "failed"
                            row.error_message = fail.error
                            row.last_status_code = fail.status_code
                            row.attempts = (row.attempts or 0) + fail.attempts
                            row.last_crawled_at = datetime.now(timezone.utc)
                            sync_run.failed_articles += 1
                    else:
                        sync_run.failed_articles += 1
                    logs.append(
                        {
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "level": "error",
                            "url": fail.url,
                            "status_code": fail.status_code,
                            "message": fail.error,
                        }
                    )

                await _refresh_sitemap_counters(db, sitemap)
                sync_run.logs_json = logs[-100:]
                await db.commit()

            finished = datetime.now(timezone.utc)
            sync_run.status = "completed"
            sync_run.finished_at = finished
            sync_run.logs_json = logs[-100:]
            sitemap.last_sync_status = "completed"
            sitemap.last_synced_at = finished
            await _refresh_sitemap_counters(db, sitemap)
            await db.commit()
            await db.refresh(sync_run)
            return sync_run

        except Exception as exc:
            finished = datetime.now(timezone.utc)
            err_text = str(exc)
            logs.append(
                {
                    "timestamp": finished.isoformat(),
                    "level": "error",
                    "message": err_text,
                }
            )
            sync_run.status = "failed"
            sync_run.error_message = err_text
            sync_run.finished_at = finished
            sync_run.logs_json = logs[-100:]
            sitemap.last_sync_status = "failed"
            sitemap.last_error = err_text
            await _refresh_sitemap_counters(db, sitemap)
            await db.commit()
            await db.refresh(sync_run)
            raise


async def run_sitemap_sync_background(
    sitemap_source_id: uuid.UUID,
    *,
    mode: str = "incremental",
    max_articles: Optional[int] = None,
) -> None:
    """Background task wrapper opening a clean async DB session."""
    service = SitemapSyncService()
    async with AsyncSessionLocal() as db:
        try:
            await service.run_sync(
                db,
                sitemap_source_id,
                mode=mode,
                max_articles=max_articles,
            )
        except Exception as exc:
            logger.error("Background sitemap sync failed for %s: %s", sitemap_source_id, exc)
