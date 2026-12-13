"""Add multi-tenant organizations, inbound email intake_source, and scope_share_links.

Revision ID: 0003_multitenancy_webhooks_sharing
Revises: 0002_bd_sitemap
Create Date: 2026-12-12 14:20:00
"""
import uuid
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_multitenancy_webhooks_sharing"
down_revision: Union[str, None] = "0002_bd_sitemap"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_ORG_SCOPED_TABLES = (
    "collections",
    "sources",
    "conversations",
    "escalations",
    "email_records",
    "projects",
)


def upgrade() -> None:
    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("slug", sa.String(128), nullable=False, unique=True),
        sa.Column("inbound_email_address", sa.String(255), nullable=True, unique=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"])
    op.create_index("ix_organizations_is_default", "organizations", ["is_default"])

    op.create_table(
        "organization_members",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(32), nullable=False, server_default="consultant"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_org_member_org_user"),
    )
    op.create_index(
        "ix_organization_members_organization_id",
        "organization_members",
        ["organization_id"],
    )
    op.create_index("ix_organization_members_user_id", "organization_members", ["user_id"])

    default_org_id = str(uuid.uuid4())
    op.execute(
        sa.text(
            "INSERT INTO organizations (id, name, slug, is_default) "
            "VALUES (CAST(:id AS uuid), 'Default Workspace', 'default', true) "
            "ON CONFLICT (slug) DO NOTHING"
        ).bindparams(id=default_org_id)
    )

    for table in _ORG_SCOPED_TABLES:
        op.add_column(
            table,
            sa.Column(
                "organization_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                nullable=True,
            ),
        )
        op.create_index(f"ix_{table}_organization_id", table, ["organization_id"])
        op.execute(
            sa.text(
                f"UPDATE {table} SET organization_id = "
                "(SELECT id FROM organizations WHERE is_default = true LIMIT 1) "
                "WHERE organization_id IS NULL"
            )
        )

    op.add_column(
        "email_records",
        sa.Column(
            "intake_source",
            sa.String(32),
            nullable=False,
            server_default="manual",
        ),
    )
    op.create_index("ix_email_records_intake_source", "email_records", ["intake_source"])
    op.create_index(
        "ix_email_records_external_message_id",
        "email_records",
        ["external_message_id"],
    )

    op.create_table(
        "scope_share_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "scope_version_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("scope_versions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("token", sa.String(128), nullable=False, unique=True),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("view_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_scope_share_links_project_id", "scope_share_links", ["project_id"])
    op.create_index(
        "ix_scope_share_links_scope_version_id", "scope_share_links", ["scope_version_id"]
    )
    op.create_index("ix_scope_share_links_token", "scope_share_links", ["token"])
    op.create_index("ix_scope_share_links_is_revoked", "scope_share_links", ["is_revoked"])


def downgrade() -> None:
    op.drop_table("scope_share_links")
    op.drop_index("ix_email_records_external_message_id", table_name="email_records")
    op.drop_index("ix_email_records_intake_source", table_name="email_records")
    op.drop_column("email_records", "intake_source")

    for table in reversed(_ORG_SCOPED_TABLES):
        op.drop_index(f"ix_{table}_organization_id", table_name=table)
        op.drop_column(table, "organization_id")

    op.drop_table("organization_members")
    op.drop_table("organizations")
