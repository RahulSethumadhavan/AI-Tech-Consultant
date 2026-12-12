"""Dashboard telemetry and PostgreSQL aggregation router."""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_organization, get_optional_user
from app.models.conversation import Conversation, Message
from app.models.email import EmailApproval, EmailDraft, EmailRecord
from app.models.knowledge import DocumentChunk, IngestionJob, Source
from app.models.organization import Organization
from app.models.scope import Meeting, Project, ScopeChange
from app.models.telemetry import AIUsageLog, EvaluationRun
from app.models.user import User
from app.services.ai.provider_router import ai_router

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class TelemetrySeriesPoint(BaseModel):
    date: str
    rag_queries: int = 0
    emails_drafted: int = 0
    avg_latency_ms: float = 0.0


class RecentActivityEntry(BaseModel):
    id: str
    module: str
    summary: str
    timestamp: str
    status: str


class DashboardSummaryResponse(BaseModel):
    total_sources: int = 0
    total_chunks: int = 0
    ingestion_jobs: int = 0
    successful_ingestions: int = 0
    failed_ingestions: int = 0
    knowledge_queries: int = 0
    email_drafts: int = 0
    email_approvals: int = 0
    pending_email_reviews: int = 0
    meetings_analyzed: int = 0
    projects_count: int = 0
    scope_changes: int = 0
    telemetry_series: list[TelemetrySeriesPoint] = Field(default_factory=list)
    recent_activity: list[RecentActivityEntry] = Field(default_factory=list)
    provider_health: dict[str, Any] = Field(default_factory=dict)


async def _scalar_int(db: AsyncSession, stmt: Any) -> int:
    result = await db.execute(stmt)
    value = result.scalar_one_or_none()
    return int(value or 0)


async def _scalar_float(db: AsyncSession, stmt: Any) -> float:
    result = await db.execute(stmt)
    value = result.scalar_one_or_none()
    return round(float(value or 0.0), 2)


def _normalize_day_key(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return str(value.isoformat())[:10]
    return str(value)[:10]


def _iso_timestamp(value: Optional[datetime]) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat()
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc).isoformat()
    return value.isoformat()


def _map_activity_status(raw_status: str) -> str:
    low = (raw_status or "").lower()
    if low in {"completed", "succeeded", "success", "indexed", "approved", "analyzed"}:
        return "success"
    if low in {"failed", "error", "rejected", "escalated"}:
        return "warning"
    return "info"


async def _build_telemetry_series(
    db: AsyncSession, *, organization_id: uuid.UUID
) -> list[TelemetrySeriesPoint]:
    rag_res = await db.execute(
        select(func.date(Message.created_at), func.count(Message.id))
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.role == "user", Conversation.organization_id == organization_id)
        .group_by(func.date(Message.created_at))
    )
    email_res = await db.execute(
        select(func.date(EmailDraft.created_at), func.count(EmailDraft.id))
        .join(EmailRecord, EmailDraft.email_id == EmailRecord.id)
        .where(EmailRecord.organization_id == organization_id)
        .group_by(func.date(EmailDraft.created_at))
    )
    latency_res = await db.execute(
        select(func.date(AIUsageLog.created_at), func.avg(AIUsageLog.latency_ms)).group_by(
            func.date(AIUsageLog.created_at)
        )
    )

    by_day: dict[str, dict[str, Any]] = {}

    for day_raw, count in rag_res.all():
        day = _normalize_day_key(day_raw)
        if not day:
            continue
        entry = by_day.setdefault(
            day, {"date": day, "rag_queries": 0, "emails_drafted": 0, "avg_latency_ms": 0.0}
        )
        entry["rag_queries"] = int(count or 0)

    for day_raw, count in email_res.all():
        day = _normalize_day_key(day_raw)
        if not day:
            continue
        entry = by_day.setdefault(
            day, {"date": day, "rag_queries": 0, "emails_drafted": 0, "avg_latency_ms": 0.0}
        )
        entry["emails_drafted"] = int(count or 0)

    for day_raw, avg_lat in latency_res.all():
        day = _normalize_day_key(day_raw)
        if not day:
            continue
        entry = by_day.setdefault(
            day, {"date": day, "rag_queries": 0, "emails_drafted": 0, "avg_latency_ms": 0.0}
        )
        entry["avg_latency_ms"] = round(float(avg_lat or 0.0), 2)

    sorted_days = sorted(by_day.keys())[-30:]
    return [TelemetrySeriesPoint(**by_day[day]) for day in sorted_days]


async def _fetch_recent_activity(
    db: AsyncSession, *, organization_id: uuid.UUID, limit: int = 10
) -> list[RecentActivityEntry]:
    entries: list[tuple[datetime, RecentActivityEntry]] = []

    jobs = (
        await db.execute(
            select(IngestionJob)
            .join(Source, IngestionJob.source_id == Source.id)
            .where(Source.organization_id == organization_id)
            .order_by(IngestionJob.created_at.desc())
            .limit(5)
        )
    ).scalars().all()
    for job in jobs:
        ts = job.created_at or datetime.now(timezone.utc)
        entries.append(
            (
                ts,
                RecentActivityEntry(
                    id=str(job.id),
                    module="Knowledge",
                    summary=f"Ingestion job ({job.job_type}) status: {job.status}",
                    timestamp=_iso_timestamp(ts),
                    status=_map_activity_status(job.status),
                ),
            )
        )

    emails = (
        await db.execute(
            select(EmailRecord)
            .where(EmailRecord.organization_id == organization_id)
            .order_by(EmailRecord.created_at.desc())
            .limit(5)
        )
    ).scalars().all()
    for email in emails:
        ts = email.created_at or datetime.now(timezone.utc)
        entries.append(
            (
                ts,
                RecentActivityEntry(
                    id=str(email.id),
                    module="Email",
                    summary=f"Email '{email.subject}' ({email.status})",
                    timestamp=_iso_timestamp(ts),
                    status=_map_activity_status(email.status),
                ),
            )
        )

    meetings = (
        await db.execute(
            select(Meeting)
            .join(Project, Meeting.project_id == Project.id)
            .where(Project.organization_id == organization_id)
            .order_by(Meeting.created_at.desc())
            .limit(5)
        )
    ).scalars().all()
    for meeting in meetings:
        ts = meeting.created_at or datetime.now(timezone.utc)
        entries.append(
            (
                ts,
                RecentActivityEntry(
                    id=str(meeting.id),
                    module="Scope",
                    summary=f"Meeting '{meeting.title}' ({meeting.status})",
                    timestamp=_iso_timestamp(ts),
                    status=_map_activity_status(meeting.status),
                ),
            )
        )

    eval_runs = (
        await db.execute(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(5))
    ).scalars().all()
    for run in eval_runs:
        ts = run.created_at or datetime.now(timezone.utc)
        entries.append(
            (
                ts,
                RecentActivityEntry(
                    id=str(run.id),
                    module="Eval",
                    summary=(
                        f"Evaluation '{run.name}': {run.passed_cases}/{run.total_cases} passed"
                    ),
                    timestamp=_iso_timestamp(ts),
                    status=_map_activity_status(run.status),
                ),
            )
        )

    entries.sort(key=lambda item: item[0], reverse=True)
    return [entry for _, entry in entries[:limit]]


async def _build_provider_health(db: AsyncSession) -> dict[str, Any]:
    health_map = await ai_router.check_providers_health(live=False)

    usage_res = await db.execute(
        select(
            func.count(AIUsageLog.id),
            func.coalesce(
                func.sum(case((AIUsageLog.fallback_used.is_(True), 1), else_=0)), 0
            ),
            func.coalesce(func.sum(case((AIUsageLog.status == "error", 1), else_=0)), 0),
            func.coalesce(func.avg(AIUsageLog.latency_ms), 0.0),
        )
    )
    row = usage_res.one_or_none()
    if row is None:
        total_calls, fallback_count, error_count, avg_latency = 0, 0, 0, 0.0
    else:
        total_calls = int(row[0] or 0)
        fallback_count = int(row[1] or 0)
        error_count = int(row[2] or 0)
        avg_latency = round(float(row[3] or 0.0), 2)

    return {
        **health_map,
        "telemetry": {
            "total_calls": total_calls,
            "fallback_count": fallback_count,
            "error_count": error_count,
            "avg_latency_ms": avg_latency,
        },
    }


@router.get("/summary", response_model=DashboardSummaryResponse)
async def get_dashboard_summary(
    db: AsyncSession = Depends(get_db),
    _user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
) -> DashboardSummaryResponse:
    """Return real PostgreSQL aggregate metrics across Knowledge, Email, Scope, and Evals."""
    org_id = current_org.id
    total_sources = await _scalar_int(
        db, select(func.count(Source.id)).where(Source.organization_id == org_id)
    )
    total_chunks = await _scalar_int(
        db,
        select(func.count(DocumentChunk.id))
        .join(Source, DocumentChunk.source_id == Source.id)
        .where(Source.organization_id == org_id),
    )
    ingestion_jobs = await _scalar_int(
        db,
        select(func.count(IngestionJob.id))
        .join(Source, IngestionJob.source_id == Source.id)
        .where(Source.organization_id == org_id),
    )
    successful_ingestions = await _scalar_int(
        db,
        select(func.count(IngestionJob.id))
        .join(Source, IngestionJob.source_id == Source.id)
        .where(
            Source.organization_id == org_id,
            IngestionJob.status.in_(["completed", "succeeded", "success"]),
        ),
    )
    failed_ingestions = await _scalar_int(
        db,
        select(func.count(IngestionJob.id))
        .join(Source, IngestionJob.source_id == Source.id)
        .where(
            Source.organization_id == org_id,
            IngestionJob.status.in_(["failed", "error"]),
        ),
    )
    knowledge_queries = await _scalar_int(
        db,
        select(func.count(Message.id))
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.role == "user", Conversation.organization_id == org_id),
    )
    email_drafts = await _scalar_int(
        db,
        select(func.count(EmailDraft.id))
        .join(EmailRecord, EmailDraft.email_id == EmailRecord.id)
        .where(EmailRecord.organization_id == org_id),
    )
    email_approvals = await _scalar_int(
        db,
        select(func.count(EmailApproval.id))
        .join(EmailRecord, EmailApproval.email_id == EmailRecord.id)
        .where(EmailRecord.organization_id == org_id, EmailApproval.decision == "approved"),
    )
    pending_email_reviews = await _scalar_int(
        db,
        select(func.count(EmailDraft.id))
        .join(EmailRecord, EmailDraft.email_id == EmailRecord.id)
        .where(
            EmailRecord.organization_id == org_id,
            EmailDraft.draft_status.in_(
                ["ai_generated", "AI-Generated Draft", "pending_review", "pending", "edited"]
            ),
        ),
    )
    meetings_analyzed = await _scalar_int(
        db,
        select(func.count(Meeting.id))
        .join(Project, Meeting.project_id == Project.id)
        .where(
            Project.organization_id == org_id,
            or_(
                Meeting.status.in_(["analyzed", "completed", "processed"]),
                Meeting.summary.is_not(None),
            ),
        ),
    )
    projects_count = await _scalar_int(
        db, select(func.count(Project.id)).where(Project.organization_id == org_id)
    )
    scope_changes = await _scalar_int(
        db,
        select(func.count(ScopeChange.id))
        .join(Project, ScopeChange.project_id == Project.id)
        .where(Project.organization_id == org_id),
    )

    telemetry_series = await _build_telemetry_series(db, organization_id=org_id)
    recent_activity = await _fetch_recent_activity(db, organization_id=org_id)
    provider_health = await _build_provider_health(db)

    return DashboardSummaryResponse(
        total_sources=total_sources,
        total_chunks=total_chunks,
        ingestion_jobs=ingestion_jobs,
        successful_ingestions=successful_ingestions,
        failed_ingestions=failed_ingestions,
        knowledge_queries=knowledge_queries,
        email_drafts=email_drafts,
        email_approvals=email_approvals,
        pending_email_reviews=pending_email_reviews,
        meetings_analyzed=meetings_analyzed,
        projects_count=projects_count,
        scope_changes=scope_changes,
        telemetry_series=telemetry_series,
        recent_activity=recent_activity,
        provider_health=provider_health,
    )
