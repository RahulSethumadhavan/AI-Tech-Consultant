"""Comprehensive automated tests for Brilliant Directories sitemap crawling, extraction, sync, RAG, and APIs."""

import csv
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import evaluations as eval_api
from app.api.v1 import knowledge as knowledge_api
from app.core.config import PROJECT_ROOT, settings
from app.core.database import get_db
from app.core.errors import ValidationError, register_exception_handlers
from app.core.security import _is_disallowed_ip, get_current_user
from app.models.conversation import Conversation
from app.models.knowledge import SitemapArticle, SitemapSource, SitemapSyncRun, Source
from app.schemas.knowledge import SitemapSourceCreate
from app.services.ai.provider_router import AIProviderRouter
from app.services.ai.types import AIProviderName, AIResponse, AITaskType
from app.services.knowledge.crawler import (
    SitemapEntry,
    WebCrawler,
    extract_article_id_from_url,
    is_support_article_url,
    normalize_url,
    parse_sitemap_entries,
)
from app.services.knowledge.embedder import LocalEmbedder
from app.services.knowledge.parser import chunk_structured_markdown, extract_article_markdown
from app.services.knowledge.rag import (
    KnowledgeRAGService,
    _GroundedRAGResponseSchema,
    wrap_untrusted_evidence,
)
from app.services.knowledge.retrieval import RetrievedEvidence, _apply_metadata_boost, retrieve_evidence
from app.services.knowledge.sitemap_sync import SitemapSyncService


def _build_test_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(knowledge_api.router, prefix=settings.API_V1_PREFIX)
    return app


def _make_scalar_res(val):
    return SimpleNamespace(scalar_one_or_none=lambda: val, scalar_one=lambda: val)


def _make_scalars_res(items):
    return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: items))


# ---------------------------------------------------------------------------
# 1. URL Normalization, Sitemap XML & Sitemap Index Parsing
# ---------------------------------------------------------------------------


def test_url_normalization_article_id_and_support_filter() -> None:
    import ipaddress

    # RFC 6052 NAT64: allows wrapped public IPv4 (162.159.140.147), blocks wrapped loopback/metadata
    assert _is_disallowed_ip(ipaddress.ip_address("64:ff9b::a29f:8c93")) is False
    assert _is_disallowed_ip(ipaddress.ip_address("64:ff9b::7f00:1")) is True
    assert _is_disallowed_ip(ipaddress.ip_address("64:ff9b::a9fe:a9fe")) is True

    raw = "https://support.brilliantdirectories.com/support/solutions/articles/12000012345-how-to-create-a-membership-plan/?utm_source=test&fbclid=xyz#steps"
    clean = normalize_url(raw)
    assert clean == "https://support.brilliantdirectories.com/support/solutions/articles/12000012345-how-to-create-a-membership-plan"
    assert extract_article_id_from_url(clean) == "12000012345"
    assert is_support_article_url(clean) is True
    assert is_support_article_url("https://support.brilliantdirectories.com/support/solutions/folders/1200001") is False


def test_parse_sitemap_entries_handles_urlset_and_sitemapindex() -> None:
    index_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<sitemap><loc>https://support.brilliantdirectories.com/support/sitemap-1.xml</loc></sitemap>"
        "</sitemapindex>"
    )
    entries, children, valid = parse_sitemap_entries(index_xml)
    assert valid is True
    assert entries == []
    assert children == ["https://support.brilliantdirectories.com/support/sitemap-1.xml"]

    urlset_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url>"
        "<loc>https://support.brilliantdirectories.com/support/solutions/articles/1001-membership-plans</loc>"
        "<lastmod>2026-01-15T10:00:00Z</lastmod>"
        "</url>"
        "<url>"
        "<loc>https://support.brilliantdirectories.com/support/solutions/articles/1001-membership-plans/?utm_medium=nav</loc>"
        "</url>"
        "<url>"
        "<loc>https://support.brilliantdirectories.com/support/solutions/folders/555-billing</loc>"
        "</url>"
        "</urlset>"
    )
    u_entries, u_children, u_valid = parse_sitemap_entries(urlset_xml)
    assert u_valid is True
    assert u_children == []
    assert len(u_entries) == 3
    assert u_entries[0].lastmod == "2026-01-15T10:00:00Z"


async def test_crawler_discover_sitemap_index_robots_and_429_retry() -> None:
    calls = {"article2": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(
                200,
                text="User-agent: *\nDisallow: /support/tickets\nAllow: /support/solutions/articles/\n",
            )
        if url == "https://support.example.com/support/sitemap.xml":
            return httpx.Response(
                200,
                text=(
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    "<sitemap><loc>https://support.example.com/support/sitemap-articles.xml</loc></sitemap>"
                    "</sitemapindex>"
                ),
            )
        if url == "https://support.example.com/support/sitemap-articles.xml":
            return httpx.Response(
                200,
                text=(
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    "<url><loc>https://support.example.com/support/solutions/articles/1001-plan/</loc><lastmod>2026-01-10</lastmod></url>"
                    "<url><loc>https://support.example.com/support/solutions/articles/1001-plan?utm_source=dup</loc></url>"
                    "<url><loc>https://support.example.com/support/solutions/articles/1002-payments</loc></url>"
                    "<url><loc>https://support.example.com/support/solutions/folders/99-index</loc></url>"
                    "</urlset>"
                ),
            )
        if url == "https://support.example.com/support/solutions/articles/1001-plan":
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text="<html><body><h1>Membership Plan Setup</h1><div id='article-body'><p>Step 1</p></div></body></html>",
            )
        if url == "https://support.example.com/support/solutions/articles/1002-payments":
            calls["article2"] += 1
            if calls["article2"] == 1:
                return httpx.Response(429, headers={"Retry-After": "0"}, text="Rate limited")
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text="<html><body><h1>Recurring Payments</h1><div id='article-body'><p>Stripe setup</p></div></body></html>",
            )
        return httpx.Response(404, text="Not Found")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
        crawler = WebCrawler(concurrency=2, max_retries=2, resolve_dns=False, client=client)
        discovery = await crawler.discover_sitemap_entries("https://support.example.com/support/sitemap.xml")

        assert discovery.reachable is True
        assert discovery.robots_allowed is True
        assert discovery.xml_valid is True
        assert discovery.nested_sitemaps == ["https://support.example.com/support/sitemap-articles.xml"]
        # Deduped to 2 articles + 1 folder = 3 total entries
        assert len(discovery.entries) == 3
        assert len(discovery.article_entries) == 2

        docs, skipped, failed = await crawler.fetch_article_batch([e.loc for e in discovery.article_entries])
        assert len(docs) == 2
        assert skipped == []
        assert failed == []
        assert calls["article2"] == 2


# ---------------------------------------------------------------------------
# 2. Freshdesk Article Extraction, Cleaning & Heading-Aware Chunking
# ---------------------------------------------------------------------------


def test_extract_article_markdown_strips_noise_and_preserves_structure() -> None:
    html = """
    <html>
      <head>
        <title>How to Configure Membership Plans : Support Portal</title>
        <link rel="canonical" href="https://support.brilliantdirectories.com/support/solutions/articles/5000558357-membership-plans" />
        <meta property="article:modified_time" content="2026-02-01T12:00:00Z" />
      </head>
      <body>
        <header><nav><a href="/login">Sign In</a><a href="/home">Main Menu</a></nav></header>
        <div class="cookie-banner">Accept cookies to continue</div>
        <main>
          <h1 class="heading">How to Configure Membership Plans</h1>
          <div id="article-body">
            <h2>1. Open Finance Settings</h2>
            <p>Navigate to <strong>Finance &gt; Membership Plans</strong> in Admin.</p>
            <ol>
              <li>Click New Membership Plan.</li>
              <li>Set monthly or yearly billing interval.</li>
            </ol>
            <table>
              <tr><th>Plan Tier</th><th>Price</th></tr>
              <tr><td>Gold</td><td>$49/mo</td></tr>
            </table>
            <pre><code>widget=membership_pricing_table</code></pre>
          </div>
        </main>
        <footer><p>Copyright 2026 Footer Links</p></footer>
      </body>
    </html>
    """
    extracted = extract_article_markdown(
        html,
        "https://support.brilliantdirectories.com/support/solutions/articles/5000558357-membership-plans",
    )
    assert extracted.title == "How to Configure Membership Plans"
    assert extracted.article_id == "5000558357"
    assert extracted.lastmod == "2026-02-01T12:00:00Z"
    assert "Sign In" not in extracted.markdown_text
    assert "Accept cookies" not in extracted.markdown_text
    assert "Footer Links" not in extracted.markdown_text
    assert "## 1. Open Finance Settings" in extracted.markdown_text
    assert "1. Click New Membership Plan." in extracted.markdown_text
    assert "| Gold | $49/mo |" in extracted.markdown_text
    assert "widget=membership_pricing_table" in extracted.markdown_text

    chunks = chunk_structured_markdown(
        extracted.markdown_text,
        chunk_size=120,
        chunk_overlap=20,
        base_metadata={
            "source_id": "src-1",
            "article_url": extracted.canonical_url,
            "article_id": extracted.article_id,
            "lastmod": extracted.lastmod,
        },
    )
    assert len(chunks) >= 1
    assert any(c.metadata.get("section_heading") == "1. Open Finance Settings" for c in chunks)
    assert all(c.metadata.get("article_id") == "5000558357" for c in chunks)


# ---------------------------------------------------------------------------
# 3. Incremental Sync, Deactivation & Pause/Resume Lifecycle
# ---------------------------------------------------------------------------


async def test_sitemap_sync_incremental_update_deactivation_and_retry() -> None:
    collection_id = uuid.uuid4()
    sitemap_id = uuid.uuid4()
    sitemap = SitemapSource(
        id=sitemap_id,
        collection_id=collection_id,
        name="Brilliant Directories Support",
        sitemap_url="https://support.example.com/support/sitemap.xml",
        source_type="sitemap",
        status="active",
        is_paused=False,
        connection_status="unknown",
        last_sync_status="idle",
        config_json={"articles_only": True, "max_concurrency": 2, "chunk_size": 800, "chunk_overlap": 100},
    )

    state = {"phase": 1}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if url == "https://support.example.com/support/sitemap.xml":
            if state["phase"] == 1:
                body = (
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    "<url><loc>https://support.example.com/support/solutions/articles/101-login</loc><lastmod>2026-01-01</lastmod></url>"
                    "<url><loc>https://support.example.com/support/solutions/articles/102-broken</loc><lastmod>2026-01-01</lastmod></url>"
                    "</urlset>"
                )
            else:
                # Phase 2: 101 modified, 102 removed from sitemap, 103 added
                body = (
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    "<url><loc>https://support.example.com/support/solutions/articles/101-login</loc><lastmod>2026-02-01</lastmod></url>"
                    "<url><loc>https://support.example.com/support/solutions/articles/103-forms</loc><lastmod>2026-02-01</lastmod></url>"
                    "</urlset>"
                )
            return httpx.Response(200, text=body)
        if url == "https://support.example.com/support/solutions/articles/101-login":
            txt = "Original login steps." if state["phase"] == 1 else "Updated login steps with 2FA reset."
            return httpx.Response(200, headers={"content-type": "text/html"}, text=f"<html><body><h1>Member Login</h1><div id='article-body'><p>{txt}</p></div></body></html>")
        if url == "https://support.example.com/support/solutions/articles/102-broken":
            return httpx.Response(500, text="Temporary Server Error")
        if url == "https://support.example.com/support/solutions/articles/103-forms":
            return httpx.Response(200, headers={"content-type": "text/html"}, text="<html><body><h1>Form Manager</h1><div id='article-body'><p>Customize registration fields.</p></div></body></html>")
        return httpx.Response(404, text="Not Found")

    # Track rows in lightweight in-memory collections behind mocked AsyncSession
    articles_store: dict[str, SitemapArticle] = {}
    sources_store: dict[uuid.UUID, Source] = {}

    class _FakeSession:
        def __init__(self) -> None:
            self._added: list[object] = []

        def add(self, obj: object) -> None:
            if getattr(obj, "id", None) is None and hasattr(obj, "id"):
                setattr(obj, "id", uuid.uuid4())
            now = datetime.now(timezone.utc)
            if hasattr(obj, "created_at") and getattr(obj, "created_at", None) is None:
                setattr(obj, "created_at", now)
            if hasattr(obj, "updated_at") and getattr(obj, "updated_at", None) is None:
                setattr(obj, "updated_at", now)
            if isinstance(obj, SitemapArticle):
                articles_store[obj.article_url] = obj
            if isinstance(obj, Source):
                sources_store[obj.id] = obj
            self._added.append(obj)

        async def flush(self) -> None:
            return None

        async def commit(self) -> None:
            return None

        async def refresh(self, obj: object) -> None:
            return None

        async def execute(self, stmt):
            sql_text = str(stmt)
            if "FROM sitemap_sources" in sql_text:
                return _make_scalar_res(sitemap)
            if "FROM sitemap_articles" in sql_text and "count(" in sql_text.lower():
                if "status = :status_1" in sql_text:
                    # Handle both indexed vs failed scalar counts cleanly by inspecting params
                    params = stmt.compile().params
                    target_status = params.get("status_1")
                    cnt = sum(1 for a in articles_store.values() if a.status == target_status)
                    return _make_scalar_res(cnt)
                if "is_active IS false" in sql_text or "is_active = false" in sql_text.lower():
                    cnt = sum(1 for a in articles_store.values() if not a.is_active)
                    return _make_scalar_res(cnt)
                return _make_scalar_res(0)
            if "coalesce(sum(sitemap_articles.chunk_count)" in sql_text.lower():
                total = sum(a.chunk_count for a in articles_store.values() if a.is_active)
                return _make_scalar_res(total)
            if "FROM sitemap_articles" in sql_text:
                return _make_scalars_res(list(articles_store.values()))
            if "FROM sources" in sql_text:
                params = stmt.compile().params
                sid = next(iter(params.values()), None)
                return _make_scalar_res(sources_store.get(sid))
            return _make_scalars_res([])

    fake_db = _FakeSession()
    embedder = LocalEmbedder(deterministic=True)
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
        crawler = WebCrawler(concurrency=2, max_retries=0, resolve_dns=False, client=client)
        svc = SitemapSyncService(crawler=crawler, embedder=embedder, resolve_dns=False)

        # Phase 1: Initial full sync
        run1 = await svc.run_sync(fake_db, sitemap_id, mode="full")
        assert run1.status == "completed"
        assert run1.discovered_urls == 2
        assert run1.new_articles == 1
        assert run1.failed_articles == 1
        assert articles_store["https://support.example.com/support/solutions/articles/101-login"].status == "indexed"
        assert articles_store["https://support.example.com/support/solutions/articles/102-broken"].status == "failed"

        # Phase 2: Incremental sync detects update (101), new (103), and deactivation (102 removed from sitemap)
        state["phase"] = 2
        run2 = await svc.run_sync(fake_db, sitemap_id, mode="incremental")
        assert run2.status == "completed"
        assert run2.updated_articles == 1
        assert run2.new_articles == 1
        assert run2.deactivated_articles == 1
        assert articles_store["https://support.example.com/support/solutions/articles/102-broken"].is_active is False
        assert articles_store["https://support.example.com/support/solutions/articles/102-broken"].status == "inactive"

        # Pause prevents sync; resume re-enables sync
        await svc.pause_source(fake_db, sitemap_id)
        assert sitemap.is_paused is True
        with pytest.raises(ValidationError):
            await svc.run_sync(fake_db, sitemap_id, mode="incremental")
        await svc.resume_source(fake_db, sitemap_id)
        assert sitemap.is_paused is False


# ---------------------------------------------------------------------------
# 4. Hybrid Retrieval Boost, Active Filtering & RAG Citation URLs
# ---------------------------------------------------------------------------


def test_retrieval_metadata_boost_and_active_sql_filter() -> None:
    e1 = RetrievedEvidence(
        chunk_id=uuid.uuid4(),
        source_id=uuid.uuid4(),
        source_title="General Admin Tips",
        source_type="sitemap_article",
        source_url="https://support.brilliantdirectories.com/support/solutions/articles/10-tips",
        collection_id=uuid.uuid4(),
        page_id=uuid.uuid4(),
        page_number=1,
        chunk_index=0,
        content="Review dashboard metrics regularly.",
        rrf_score=0.020,
        section_heading="Overview",
    )
    e2 = RetrievedEvidence(
        chunk_id=uuid.uuid4(),
        source_id=uuid.uuid4(),
        source_title="Configuring Recurring Payments",
        source_type="sitemap_article",
        source_url="https://support.brilliantdirectories.com/support/solutions/articles/20-recurring-payments",
        collection_id=uuid.uuid4(),
        page_id=uuid.uuid4(),
        page_number=1,
        chunk_index=0,
        content="Enable monthly or yearly intervals.",
        rrf_score=0.019,
        section_heading="Recurring Payments Setup",
    )
    ranked = _apply_metadata_boost("How to configure recurring payments?", [e1, e2], top_k=2)
    assert ranked[0].chunk_id == e2.chunk_id

    wrapped = wrap_untrusted_evidence(e2, 1)
    assert "https://support.brilliantdirectories.com/support/solutions/articles/20-recurring-payments" in wrapped
    assert "Recurring Payments Setup" in wrapped


async def test_retrieve_evidence_excludes_inactive_sources() -> None:
    executed_sql: list[str] = []

    class _RecordingDB:
        async def execute(self, stmt):
            executed_sql.append(str(stmt))
            return SimpleNamespace(all=lambda: [])

    hits = await retrieve_evidence(
        _RecordingDB(),
        "membership plans",
        embedder=LocalEmbedder(deterministic=True),
    )
    assert hits == []
    assert len(executed_sql) == 2
    assert all("is_active" in sql for sql in executed_sql)


async def test_rag_preserves_official_source_url_and_abstains_when_missing() -> None:
    source_id = uuid.uuid4()
    page_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    conv_id = uuid.uuid4()
    official_url = "https://support.brilliantdirectories.com/support/solutions/articles/123-membership"

    evidence = RetrievedEvidence(
        chunk_id=chunk_id,
        source_id=source_id,
        source_title="How to Create Membership Plans",
        source_type="sitemap_article",
        source_url=official_url,
        collection_id=uuid.uuid4(),
        page_id=page_id,
        page_number=1,
        chunk_index=0,
        content="Navigate to Finance > Membership Plans to add tiers and configure recurring pricing.",
        rrf_score=0.032,
        vector_score=0.88,
        section_heading="Finance Settings",
    )

    mock_db = AsyncMock()

    def _assign_id(obj):
        if getattr(obj, "id", None) is None:
            setattr(obj, "id", uuid.uuid4())

    mock_db.add = MagicMock(side_effect=_assign_id)
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()

    async def fake_execute(stmt):
        if "FROM collections" in str(stmt):
            return _make_scalar_res(SimpleNamespace(id=uuid.uuid4(), name="Default Collection", is_default=True))
        return _make_scalar_res(None)

    mock_db.execute = AsyncMock(side_effect=fake_execute)

    router = MagicMock(spec=AIProviderRouter)
    router.execute = AsyncMock(
        return_value=AIResponse(
            task_type=AITaskType.RAG_QA,
            raw_text="{}",
            parsed_output=_GroundedRAGResponseSchema(
                answer="**Answer**\nGo to Finance > Membership Plans [1].\n\n**Official Sources**\n- [How to Create Membership Plans](" + official_url + ")",
                cited_chunk_ids=[str(chunk_id)],
                cited_numbers=[1],
                insufficient_evidence=False,
                confidence=0.92,
                missing_reason="",
            ),
            provider_used=AIProviderName.GEMINI,
            model_used="gemini-3.5-flash",
            fallback_used=False,
            latency_ms=120,
        )
    )

    mock_retriever = AsyncMock(return_value=[evidence])
    rag_svc = KnowledgeRAGService(ai_router=router, retriever=mock_retriever)
    res = await rag_svc.answer_query(mock_db, query="How do I create membership plans?", conversation_id=None)

    assert res.insufficient_evidence is False
    assert len(res.citations) == 1
    assert res.citations[0].source_url == official_url

    # Missing evidence triggers clean abstention + escalation
    rag_svc.retriever = AsyncMock(return_value=[])
    abstain = await rag_svc.answer_query(mock_db, query="Does BD support SAP ABAP RFC?", conversation_id=None)
    assert abstain.insufficient_evidence is True
    assert abstain.citations == []
    assert "insufficient" in abstain.answer.lower() or "could not verify" in abstain.answer.lower()


# ---------------------------------------------------------------------------
# 5. FastAPI /api/v1/knowledge/sitemaps* Endpoints
# ---------------------------------------------------------------------------


def test_knowledge_sitemap_api_endpoints(sample_user) -> None:
    app = _build_test_app()
    sitemap_id = uuid.uuid4()
    collection_id = uuid.uuid4()
    now = datetime.now(timezone.utc)

    sitemap_obj = SitemapSource(
        id=sitemap_id,
        collection_id=collection_id,
        name="Brilliant Directories Support",
        sitemap_url="https://support.brilliantdirectories.com/support/sitemap.xml",
        source_type="sitemap",
        status="active",
        is_paused=False,
        connection_status="connected",
        last_sync_status="completed",
        total_urls_discovered=1560,
        ingested_count=25,
        failed_count=1,
        inactive_count=0,
        total_chunks=110,
        last_synced_at=now,
        config_json={"articles_only": True},
        created_at=now,
        updated_at=now,
    )
    article_obj = SitemapArticle(
        id=uuid.uuid4(),
        sitemap_source_id=sitemap_id,
        source_id=uuid.uuid4(),
        article_url="https://support.brilliantdirectories.com/support/solutions/articles/1001-plan",
        canonical_url="https://support.brilliantdirectories.com/support/solutions/articles/1001-plan",
        article_id="1001",
        title="How to Configure Membership Plans",
        status="indexed",
        is_active=True,
        chunk_count=4,
        attempts=1,
        created_at=now,
        updated_at=now,
    )
    run_obj = SitemapSyncRun(
        id=uuid.uuid4(),
        sitemap_source_id=sitemap_id,
        run_type="incremental",
        status="completed",
        discovered_urls=1560,
        new_articles=25,
        updated_articles=0,
        unchanged_articles=0,
        deactivated_articles=0,
        failed_articles=1,
        logs_json=[{"level": "info", "message": "Sync complete"}],
        started_at=now,
        finished_at=now,
        created_at=now,
    )

    mock_db = AsyncMock()
    mock_db.commit = AsyncMock()

    async def fake_execute(stmt):
        sql = str(stmt)
        if "FROM sitemap_articles" in sql:
            return _make_scalars_res([article_obj])
        if "FROM sitemap_sync_runs" in sql:
            return _make_scalars_res([run_obj])
        if "FROM sitemap_sources" in sql:
            if "WHERE sitemap_sources.id" in sql:
                return _make_scalar_res(sitemap_obj)
            return _make_scalars_res([sitemap_obj])
        return _make_scalar_res(None)

    mock_db.execute = AsyncMock(side_effect=fake_execute)

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: sample_user
    app.dependency_overrides[knowledge_api.require_user_or_crawl_token] = lambda: sample_user

    try:
        with (
            patch.object(SitemapSyncService, "create_or_get_source", AsyncMock(return_value=sitemap_obj)),
            patch.object(
                SitemapSyncService,
                "test_connection",
                AsyncMock(
                    return_value={
                        "sitemap_url": sitemap_obj.sitemap_url,
                        "reachable": True,
                        "robots_allowed": True,
                        "xml_valid": True,
                        "total_urls_discovered": 1719,
                        "article_urls_discovered": 1560,
                        "nested_sitemaps_count": 0,
                        "latency_ms": 145,
                        "error": None,
                    }
                ),
            ),
            patch.object(SitemapSyncService, "run_sync", AsyncMock(return_value=run_obj)),
            patch.object(SitemapSyncService, "pause_source", AsyncMock(return_value=sitemap_obj)),
            patch.object(SitemapSyncService, "resume_source", AsyncMock(return_value=sitemap_obj)),
        ):
            with TestClient(app) as client:
                r_create = client.post("/api/v1/knowledge/sitemaps", json={})
                assert r_create.status_code == 201
                assert r_create.json()["name"] == "Brilliant Directories Support"

                r_list = client.get("/api/v1/knowledge/sitemaps")
                assert r_list.status_code == 200
                assert len(r_list.json()) == 1

                r_status = client.get(f"/api/v1/knowledge/sitemaps/{sitemap_id}/status")
                assert r_status.status_code == 200
                assert r_status.json()["total_urls_discovered"] == 1560

                r_test = client.post(f"/api/v1/knowledge/sitemaps/{sitemap_id}/test")
                assert r_test.status_code == 200
                assert r_test.json()["article_urls_discovered"] == 1560

                r_ingest = client.post(
                    f"/api/v1/knowledge/sitemaps/{sitemap_id}/ingest",
                    json={"max_articles": 25, "run_in_background": False},
                )
                assert r_ingest.status_code == 200
                assert r_ingest.json()["status"] == "completed"

                r_sync = client.post(
                    f"/api/v1/knowledge/sitemaps/{sitemap_id}/sync",
                    json={"run_in_background": False},
                )
                assert r_sync.status_code == 200

                r_retry = client.post(
                    f"/api/v1/knowledge/sitemaps/{sitemap_id}/retry-failed",
                    json={"run_in_background": False},
                )
                assert r_retry.status_code == 200

                r_pause = client.post(f"/api/v1/knowledge/sitemaps/{sitemap_id}/pause")
                assert r_pause.status_code == 200

                r_resume = client.post(f"/api/v1/knowledge/sitemaps/{sitemap_id}/resume")
                assert r_resume.status_code == 200

                r_articles = client.get(f"/api/v1/knowledge/sitemaps/{sitemap_id}/articles")
                assert r_articles.status_code == 200
                assert r_articles.json()[0]["article_id"] == "1001"

                r_logs = client.get(f"/api/v1/knowledge/sitemaps/{sitemap_id}/logs")
                assert r_logs.status_code == 200
                assert r_logs.json()[0]["new_articles"] == 25
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# 6. Brilliant Directories 24-Question Evaluation Dataset Verification
# ---------------------------------------------------------------------------


def test_brilliant_directories_eval_dataset_passes_offline_suite() -> None:
    csv_path = PROJECT_ROOT / "evals" / "datasets" / "brilliant_directories_qa.csv"
    assert csv_path.is_file()
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) >= 20
    assert any(r["should_abstain"].lower() == "true" for r in rows)
    assert any(r["should_abstain"].lower() == "false" for r in rows)

    runner, _ = eval_api._load_eval_runner()
    report = runner.run_offline_eval(
        datasets_dir=PROJECT_ROOT / "evals" / "datasets",
        dataset_filter="brilliant_directories_qa",
    )
    assert report["total_cases"] == len(rows)
    assert report["passed_cases"] == report["total_cases"]
    assert report["metrics"]["citation_accuracy"] == 1.0
    assert report["metrics"]["insufficient_evidence_abstention"] == 1.0


def test_bulk_delete_sources_and_conversations_api(sample_user) -> None:
    app = _build_test_app()
    sitemap_id = uuid.uuid4()
    src1 = Source(
        id=uuid.uuid4(),
        collection_id=uuid.uuid4(),
        title="Article One",
        source_type="web",
        status="ready",
        metadata_json={"sitemap_source_id": str(sitemap_id)},
    )
    src2 = Source(
        id=uuid.uuid4(),
        collection_id=src1.collection_id,
        title="Article Two",
        source_type="web",
        status="ready",
        metadata_json={"sitemap_source_id": str(sitemap_id)},
    )
    conv1 = Conversation(
        id=uuid.uuid4(),
        user_id=sample_user.id,
        title="Recent query 1",
    )
    conv2 = Conversation(
        id=uuid.uuid4(),
        user_id=sample_user.id,
        title="Recent query 2",
    )
    sitemap_obj = SitemapSource(
        id=sitemap_id,
        collection_id=src1.collection_id,
        name="Brilliant Directories Support",
        sitemap_url="https://support.brilliantdirectories.com/support/sitemap.xml",
    )

    mock_db = AsyncMock()
    mock_db.delete = AsyncMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()

    async def fake_execute(stmt):
        sql = str(stmt)
        if "UPDATE sitemap_articles" in sql:
            return _make_scalar_res(None)
        if "FROM sources" in sql:
            return _make_scalars_res([src1, src2])
        if "FROM sitemap_sources" in sql:
            return _make_scalars_res([sitemap_obj])
        if "FROM conversations" in sql:
            if "WHERE conversations.id =" in sql:
                return _make_scalar_res(conv1)
            return _make_scalars_res([conv1, conv2])
        if "count(" in sql.lower() or "coalesce(" in sql.lower():
            return _make_scalar_res(0)
        return _make_scalars_res([])

    mock_db.execute = AsyncMock(side_effect=fake_execute)

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: sample_user

    try:
        with TestClient(app) as client:
            r_bulk_src = client.post(
                "/api/v1/knowledge/sources/bulk-delete",
                json={"source_ids": [str(src1.id), str(src2.id)]},
            )
            assert r_bulk_src.status_code == 200
            assert r_bulk_src.json()["deleted_count"] == 2

            r_bulk_conv = client.post(
                "/api/v1/knowledge/conversations/bulk-delete",
                json={"conversation_ids": [str(conv1.id), str(conv2.id)]},
            )
            assert r_bulk_conv.status_code == 200
            assert r_bulk_conv.json()["deleted_count"] == 2

            r_del_conv = client.delete(f"/api/v1/knowledge/conversations/{conv1.id}")
            assert r_del_conv.status_code == 200
            assert r_del_conv.json()["deleted"] is True
    finally:
        app.dependency_overrides.clear()
