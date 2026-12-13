"""Tests verifying all SQLAlchemy models, pgvector/tsvector indexes, and Alembic migration."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import TSVECTOR

import app.models  # noqa: F401
from app.core.database import Base

EXPECTED_TABLES = {
    "users",
    "collections",
    "sources",
    "document_pages",
    "document_chunks",
    "ingestion_jobs",
    "conversations",
    "messages",
    "citations",
    "escalations",
    "email_records",
    "email_classifications",
    "email_drafts",
    "email_approvals",
    "email_feedback",
    "projects",
    "meetings",
    "requirements",
    "estimates",
    "scope_versions",
    "scope_changes",
    "ai_usage_logs",
    "evaluation_runs",
    "sitemap_sources",
    "sitemap_articles",
    "sitemap_sync_runs",
}


def test_all_expected_tables_registered_in_metadata() -> None:
    registered = set(Base.metadata.tables.keys())
    missing = EXPECTED_TABLES - registered
    assert not missing, f"Missing SQLAlchemy tables: {missing}"


def test_document_chunks_vector_tsvector_and_indexes() -> None:
    table = Base.metadata.tables["document_chunks"]
    assert isinstance(table.c.embedding.type, Vector)
    assert table.c.embedding.type.dim == 384
    assert isinstance(table.c.search_tsv.type, TSVECTOR)
    assert "embedding_model" in table.c

    index_map = {idx.name: idx for idx in table.indexes}
    assert "ix_document_chunks_search_tsv" in index_map
    assert index_map["ix_document_chunks_search_tsv"].dialect_options["postgresql"]["using"] == "gin"

    assert "ix_document_chunks_embedding_hnsw" in index_map
    hnsw_opts = index_map["ix_document_chunks_embedding_hnsw"].dialect_options["postgresql"]
    assert hnsw_opts["using"] == "hnsw"
    assert hnsw_opts["ops"] == {"embedding": "vector_cosine_ops"}


def test_alembic_initial_migration_loads_cleanly() -> None:
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    script = ScriptDirectory.from_config(alembic_cfg)
    revisions = list(script.walk_revisions())
    assert len(revisions) == 3
    assert {r.revision for r in revisions} == {
        "0001_initial_schema",
        "0002_bd_sitemap",
        "0003_multitenancy_sharing",
    }
    assert all(len(r.revision) <= 32 for r in revisions)
