"""Meeting & Scope models: Project, Meeting, Requirement, Estimate, ScopeVersion, ScopeChange."""

import uuid
from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Project(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Consulting engagement project grouping meetings, requirements, estimates, and scopes."""

    __tablename__ = "projects"

    owner_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    client_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="discovery", index=True)
    current_scope_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    meetings: Mapped[List["Meeting"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    requirements: Mapped[List["Requirement"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    estimates: Mapped[List["Estimate"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )
    scope_versions: Mapped[List["ScopeVersion"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ScopeVersion.version_number",
    )


class Meeting(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Discovery meeting transcript and AI-generated structured summary."""

    __tablename__ = "meetings"

    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    meeting_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    participants_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    transcript_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_file_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="uploaded", index=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    project: Mapped[Optional["Project"]] = relationship(back_populates="meetings")


class Requirement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Extracted project requirement with certainty category and KB feasibility assessment."""

    __tablename__ = "requirements"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    meeting_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meetings.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(32), nullable=False, default="confirmed", index=True
    )
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="must")
    feasibility_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unknown"
    )
    feasibility_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    supporting_citations_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )

    project: Mapped["Project"] = relationship(back_populates="requirements")


class Estimate(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """3-point PERT estimate (optimistic, likely, pessimistic) for project scoping."""

    __tablename__ = "estimates"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scope_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    optimistic_hours: Mapped[float] = mapped_column(Float, nullable=False)
    likely_hours: Mapped[float] = mapped_column(Float, nullable=False)
    pessimistic_hours: Mapped[float] = mapped_column(Float, nullable=False)
    expected_hours: Mapped[float] = mapped_column(Float, nullable=False)
    hourly_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default="USD")
    total_cost_estimate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    assumptions_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    breakdown_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    created_by_ai: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    project: Mapped["Project"] = relationship(back_populates="estimates")


class ScopeVersion(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Versioned scope baseline snapshot and generated proposal markdown."""

    __tablename__ = "scope_versions"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    proposal_markdown: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    project: Mapped["Project"] = relationship(back_populates="scope_versions")


class ScopeChange(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Diff item comparing two ScopeVersions (added, modified, removed)."""

    __tablename__ = "scope_changes"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    from_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.id", ondelete="SET NULL"),
        nullable=True,
    )
    to_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    change_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class ScopeShareLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Read-only shareable link for a locked ScopeVersion baseline."""

    __tablename__ = "scope_share_links"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scope_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scope_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organization_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    token: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_viewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
