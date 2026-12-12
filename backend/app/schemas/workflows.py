"""Pydantic v2 schemas for Email Assistant, Meeting & Scope, and Telemetry/Evaluations."""

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMBaseSchema


# --- Email Assistant ---


class EmailCreate(BaseModel):
    sender_email: EmailStr
    sender_name: Optional[str] = None
    recipient_email: Optional[EmailStr] = None
    subject: str = Field(min_length=1, max_length=512)
    raw_body: str = Field(min_length=1)
    external_message_id: Optional[str] = None


class EmailClassificationRead(ORMBaseSchema):
    id: uuid.UUID
    email_id: uuid.UUID
    category: str
    urgency: str
    sentiment: str
    risk_level: str
    confidence: float
    rationale: Optional[str] = None
    provider_used: str
    model_used: str
    fallback_used: bool
    created_at: datetime


class EmailDraftRead(ORMBaseSchema):
    id: uuid.UUID
    email_id: uuid.UUID
    version: int
    subject: str
    body: str
    draft_status: str
    citations_json: list[dict[str, Any]]
    provider_used: str
    model_used: str
    fallback_used: bool
    created_by: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime


class EmailApprovalRead(ORMBaseSchema):
    id: uuid.UUID
    email_id: uuid.UUID
    draft_id: uuid.UUID
    reviewer_id: Optional[uuid.UUID] = None
    decision: str
    notes: Optional[str] = None
    consecutive_approval_count: int
    created_at: datetime


class EmailFeedbackCreate(BaseModel):
    draft_id: Optional[uuid.UUID] = None
    rating: int = Field(ge=-1, le=5)
    edited_diff: Optional[str] = None
    comment: Optional[str] = None


class EmailFeedbackRead(ORMBaseSchema):
    id: uuid.UUID
    email_id: uuid.UUID
    draft_id: Optional[uuid.UUID] = None
    user_id: Optional[uuid.UUID] = None
    rating: int
    edited_diff: Optional[str] = None
    comment: Optional[str] = None
    created_at: datetime


class EmailRecordRead(ORMBaseSchema):
    id: uuid.UUID
    user_id: Optional[uuid.UUID] = None
    organization_id: Optional[uuid.UUID] = None
    intake_source: str = "manual"
    external_message_id: Optional[str] = None
    sender_email: str
    sender_name: Optional[str] = None
    recipient_email: Optional[str] = None
    subject: str
    raw_body: str
    received_at: Optional[datetime] = None
    status: str
    created_at: datetime
    updated_at: datetime


# --- Meeting & Scope ---


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    client_name: Optional[str] = Field(default=None, max_length=255)
    description: Optional[str] = None


class ProjectRead(ORMBaseSchema):
    id: uuid.UUID
    owner_id: Optional[uuid.UUID] = None
    organization_id: Optional[uuid.UUID] = None
    name: str
    client_name: Optional[str] = None
    description: Optional[str] = None
    status: str
    current_scope_version_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime


class ScopeShareLinkCreate(BaseModel):
    expires_in_days: Optional[int] = Field(default=None, ge=1, le=365)


class ScopeShareLinkRead(ORMBaseSchema):
    id: uuid.UUID
    project_id: uuid.UUID
    scope_version_id: uuid.UUID
    organization_id: Optional[uuid.UUID] = None
    token: str
    expires_at: Optional[datetime] = None
    is_revoked: bool
    view_count: int
    last_viewed_at: Optional[datetime] = None
    created_at: datetime


class MeetingCreate(BaseModel):
    project_id: Optional[uuid.UUID] = None
    title: str = Field(min_length=1, max_length=512)
    meeting_date: Optional[datetime] = None
    participants_json: list[str] = Field(default_factory=list)
    transcript_text: str = Field(min_length=1)


class MeetingRead(ORMBaseSchema):
    id: uuid.UUID
    project_id: Optional[uuid.UUID] = None
    title: str
    meeting_date: Optional[datetime] = None
    participants_json: list[str]
    transcript_text: str
    summary: Optional[str] = None
    status: str
    created_by: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime


class RequirementRead(ORMBaseSchema):
    id: uuid.UUID
    project_id: uuid.UUID
    meeting_id: Optional[uuid.UUID] = None
    code: str
    title: str
    description: str
    category: str
    priority: str
    feasibility_status: str
    feasibility_notes: Optional[str] = None
    supporting_citations_json: list[dict[str, Any]]
    created_at: datetime
    updated_at: datetime


class EstimateRead(ORMBaseSchema):
    id: uuid.UUID
    project_id: uuid.UUID
    scope_version_id: Optional[uuid.UUID] = None
    title: str
    optimistic_hours: float
    likely_hours: float
    pessimistic_hours: float
    expected_hours: float
    hourly_rate: Optional[float] = None
    currency: str
    total_cost_estimate: Optional[float] = None
    assumptions_json: list[str]
    breakdown_json: list[dict[str, Any]]
    created_by_ai: bool
    created_at: datetime


class ScopeVersionRead(ORMBaseSchema):
    id: uuid.UUID
    project_id: uuid.UUID
    version_number: int
    label: str
    is_locked: bool
    snapshot_json: dict[str, Any]
    proposal_markdown: Optional[str] = None
    locked_at: Optional[datetime] = None
    locked_by: Optional[uuid.UUID] = None
    created_at: datetime


class ScopeChangeRead(ORMBaseSchema):
    id: uuid.UUID
    project_id: uuid.UUID
    from_version_id: Optional[uuid.UUID] = None
    to_version_id: uuid.UUID
    change_type: str
    entity_type: str
    entity_ref: str
    summary: str
    details_json: dict[str, Any]
    created_at: datetime


# --- Telemetry & Evaluations ---


class AIUsageLogRead(ORMBaseSchema):
    id: uuid.UUID
    task_type: str
    provider: str
    model: str
    fallback_used: bool
    fallback_from_provider: Optional[str] = None
    status: str
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: int
    request_id: Optional[str] = None
    user_id: Optional[uuid.UUID] = None
    created_at: datetime


class EvaluationRunRead(ORMBaseSchema):
    id: uuid.UUID
    name: str
    dataset_name: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    avg_faithfulness: Optional[float] = None
    avg_relevancy: Optional[float] = None
    avg_latency_ms: Optional[float] = None
    status: str
    results_json: list[dict[str, Any]]
    triggered_by: Optional[uuid.UUID] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
