"""Export all SQLAlchemy models so Alembic and metadata inspection discover every table."""

from app.models.collection import Collection
from app.models.conversation import Citation, Conversation, Escalation, Message
from app.models.email import (
    EmailApproval,
    EmailClassification,
    EmailDraft,
    EmailFeedback,
    EmailRecord,
)
from app.models.knowledge import DocumentChunk, DocumentPage, IngestionJob, Source
from app.models.scope import (
    Estimate,
    Meeting,
    Project,
    Requirement,
    ScopeChange,
    ScopeVersion,
)
from app.models.telemetry import AIUsageLog, EvaluationRun
from app.models.user import User

__all__ = [
    "User",
    "Collection",
    "Source",
    "DocumentPage",
    "DocumentChunk",
    "IngestionJob",
    "Conversation",
    "Message",
    "Citation",
    "Escalation",
    "EmailRecord",
    "EmailClassification",
    "EmailDraft",
    "EmailApproval",
    "EmailFeedback",
    "Project",
    "Meeting",
    "Requirement",
    "Estimate",
    "ScopeVersion",
    "ScopeChange",
    "AIUsageLog",
    "EvaluationRun",
]
