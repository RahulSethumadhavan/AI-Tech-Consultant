"""Email Assistant models: EmailRecord, EmailClassification, EmailDraft, EmailApproval, EmailFeedback."""

import uuid
from datetime import datetime
from typing import Any, List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.mixins import CreatedAtMixin, TimestampMixin, UUIDPrimaryKeyMixin


class EmailRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Inbound client email stored for triage, drafting, and approval workflow."""

    __tablename__ = "email_records"

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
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
    intake_source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual", index=True)
    external_message_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    sender_email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    sender_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recipient_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    subject: Mapped[str] = mapped_column(String(512), nullable=False)
    raw_body: Mapped[str] = mapped_column(Text, nullable=False)
    raw_eml_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    received_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="new", index=True)

    classifications: Mapped[List["EmailClassification"]] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
    )
    drafts: Mapped[List["EmailDraft"]] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
        order_by="EmailDraft.version",
    )
    approvals: Mapped[List["EmailApproval"]] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
    )
    feedback_entries: Mapped[List["EmailFeedback"]] = relationship(
        back_populates="email",
        cascade="all, delete-orphan",
    )


class EmailClassification(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Groq-powered classification across category, urgency, sentiment, and risk."""

    __tablename__ = "email_classifications"

    email_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("email_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    urgency: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    sentiment: Mapped[str] = mapped_column(String(32), nullable=False, default="neutral")
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, default="low")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    provider_used: Mapped[str] = mapped_column(String(64), nullable=False, default="groq")
    model_used: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    fallback_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    email: Mapped["EmailRecord"] = relationship(back_populates="classifications")


class EmailDraft(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """AI-generated or human-edited email response draft with KB citations."""

    __tablename__ = "email_drafts"

    email_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("email_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    subject: Mapped[str] = mapped_column(String(512), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    draft_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="ai_generated", index=True
    )
    citations_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    provider_used: Mapped[str] = mapped_column(String(64), nullable=False, default="groq")
    model_used: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    fallback_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    email: Mapped["EmailRecord"] = relationship(back_populates="drafts")


class EmailApproval(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Human approval/rejection/escalation audit entry for an email draft."""

    __tablename__ = "email_approvals"

    email_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("email_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    draft_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("email_drafts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reviewer_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    consecutive_approval_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    email: Mapped["EmailRecord"] = relationship(back_populates="approvals")


class EmailFeedback(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Consultant feedback and edit deltas recorded on email drafts."""

    __tablename__ = "email_feedback"

    email_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("email_records.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    draft_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("email_drafts.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    rating: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    edited_diff: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    email: Mapped["EmailRecord"] = relationship(back_populates="feedback_entries")
