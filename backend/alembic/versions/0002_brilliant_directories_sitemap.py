"""Add sitemap_sources, sitemap_articles, sitemap_sync_runs, and sources.is_active.

Revision ID: 0002_bd_sitemap
Revises: 0001_initial_schema
Create Date: 2026-12-12 11:35:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_bd_sitemap"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "sources",
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.create_index("ix_sources_is_active", "sources", ["is_active"])

    op.create_table(
        "sitemap_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "collection_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("collections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("sitemap_url", sa.Text(), nullable=False, unique=True),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="sitemap"),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("is_paused", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("connection_status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("last_sync_status", sa.String(32), nullable=False, server_default="idle"),
        sa.Column("total_urls_discovered", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ingested_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("inactive_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_chunks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "config_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sitemap_sources_collection_id", "sitemap_sources", ["collection_id"])
    op.create_index("ix_sitemap_sources_status", "sitemap_sources", ["status"])

    op.create_table(
        "sitemap_articles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "sitemap_source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sitemap_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sources.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("article_url", sa.Text(), nullable=False),
        sa.Column("canonical_url", sa.Text(), nullable=True),
        sa.Column("article_id", sa.String(128), nullable=True),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("lastmod", sa.String(64), nullable=True),
        sa.Column("content_hash", sa.String(128), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("last_status_code", sa.Integer(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_crawled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sitemap_articles_sitemap_source_id", "sitemap_articles", ["sitemap_source_id"])
    op.create_index("ix_sitemap_articles_source_id", "sitemap_articles", ["source_id"])
    op.create_index("ix_sitemap_articles_article_id", "sitemap_articles", ["article_id"])
    op.create_index("ix_sitemap_articles_content_hash", "sitemap_articles", ["content_hash"])
    op.create_index("ix_sitemap_articles_status", "sitemap_articles", ["status"])
    op.create_index("ix_sitemap_articles_is_active", "sitemap_articles", ["is_active"])
    op.create_index(
        "ix_sitemap_articles_sitemap_url",
        "sitemap_articles",
        ["sitemap_source_id", "article_url"],
        unique=True,
    )

    op.create_table(
        "sitemap_sync_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "sitemap_source_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sitemap_sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("run_type", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="running"),
        sa.Column("discovered_urls", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("new_articles", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_articles", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unchanged_articles", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deactivated_articles", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_articles", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "logs_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sitemap_sync_runs_sitemap_source_id", "sitemap_sync_runs", ["sitemap_source_id"])
    op.create_index("ix_sitemap_sync_runs_status", "sitemap_sync_runs", ["status"])


def downgrade() -> None:
    op.drop_table("sitemap_sync_runs")
    op.drop_table("sitemap_articles")
    op.drop_table("sitemap_sources")
    op.drop_index("ix_sources_is_active", table_name="sources")
    op.drop_column("sources", "is_active")
