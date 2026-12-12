"""Email Assistant API router: intake, classification, KB-grounded drafting, and HITL approvals."""

import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request, UploadFile
from pydantic import BaseModel, Field, ValidationError as PydanticValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.errors import NotFoundError, ValidationError
from app.core.security import get_current_organization, get_optional_user
from app.models.email import EmailRecord
from app.models.organization import Organization
from app.models.user import User
from app.schemas.workflows import (
    EmailApprovalRead,
    EmailClassificationRead,
    EmailCreate,
    EmailDraftRead,
    EmailFeedbackCreate,
    EmailFeedbackRead,
    EmailRecordRead,
)
from app.services.email.assistant import EmailAssistantService, validate_email_draft
from app.services.email.parser import parse_email_bytes, parse_manual_email
from app.services.email.webhook import (
    parse_generic_webhook,
    parse_postmark_webhook,
    parse_sendgrid_webhook,
    resolve_webhook_organization,
    verify_inbound_webhook_secret,
)

router = APIRouter(prefix="/emails", tags=["emails"])


class DraftEditRequest(BaseModel):
    subject: Optional[str] = Field(default=None, max_length=512)
    body: str = Field(min_length=1)


class ApprovalDecisionRequest(BaseModel):
    draft_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None


class RegenerateDraftRequest(BaseModel):
    instructions: Optional[str] = None


class EscalateEmailRequest(BaseModel):
    reason: str = Field(min_length=1)
    severity: str = Field(default="high")


def _get_email_service() -> EmailAssistantService:
    return EmailAssistantService()


def _serialize_email_summary(record: EmailRecord) -> dict[str, Any]:
    latest_cls = record.classifications[-1] if record.classifications else None
    latest_draft = record.drafts[-1] if record.drafts else None
    validation = (
        validate_email_draft(
            latest_draft.body,
            list(latest_draft.citations_json or []),
            category=latest_cls.category if latest_cls else "Other",
            risk_level=latest_cls.risk_level if latest_cls else "low",
        ).to_dict()
        if latest_draft is not None
        else None
    )
    return {
        "email": EmailRecordRead.model_validate(record).model_dump(mode="json"),
        "classification": (
            EmailClassificationRead.model_validate(latest_cls).model_dump(mode="json")
            if latest_cls is not None
            else None
        ),
        "draft": (
            EmailDraftRead.model_validate(latest_draft).model_dump(mode="json")
            if latest_draft is not None
            else None
        ),
        "validation": validation,
    }


@router.post("/analyze")
async def analyze_email(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """Analyze a manual JSON email payload or an uploaded .eml/.txt file."""
    content_type = request.headers.get("content-type", "").lower()
    intake_source = "manual"
    if "multipart/form-data" in content_type:
        intake_source = "file_upload"
        form = await request.form()
        uploaded = form.get("file")
        if uploaded is None or not hasattr(uploaded, "read"):
            raise ValidationError("Multipart request must include a 'file' (.eml or .txt)")
        assert isinstance(uploaded, UploadFile) or hasattr(uploaded, "read")
        raw_bytes = await uploaded.read()
        filename = getattr(uploaded, "filename", None) or "upload.eml"
        parsed = parse_email_bytes(
            raw_bytes,
            filename=filename,
            sender_email_override=(
                str(form.get("sender_email")) if form.get("sender_email") else None
            ),
            sender_name_override=(
                str(form.get("sender_name")) if form.get("sender_name") else None
            ),
            recipient_email_override=(
                str(form.get("recipient_email")) if form.get("recipient_email") else None
            ),
            subject_override=str(form.get("subject")) if form.get("subject") else None,
        )
    else:
        try:
            body_json = await request.json()
            payload = EmailCreate.model_validate(body_json)
        except (ValueError, PydanticValidationError) as exc:
            raise ValidationError(f"Invalid email JSON payload: {exc}") from exc
        parsed = parse_manual_email(payload)

    result = await service.analyze_email(
        db,
        parsed,
        user_id=current_user.id if current_user else None,
        organization_id=current_org.id,
        intake_source=intake_source,
    )
    return {
        "email": EmailRecordRead.model_validate(result["email"]).model_dump(mode="json"),
        "classification": EmailClassificationRead.model_validate(result["classification"]).model_dump(
            mode="json"
        ),
        "intent": result["intent"],
        "draft": EmailDraftRead.model_validate(result["draft"]).model_dump(mode="json"),
        "validation": result["validation"],
        "auto_send_executed": result["auto_send_executed"],
    }


@router.post("/webhooks/inbound")
async def inbound_email_webhook(
    request: Request,
    workspace: Optional[str] = Query(default=None),
    provider: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """Automated inbound email webhook (Postmark JSON, SendGrid Inbound Parse, or Generic JSON).

    Emails land directly in /emails with AI classification and KB-grounded draft.
    Human approval is always required before any reply is sent (auto_send_executed=False).
    """
    verify_inbound_webhook_secret(request)
    content_type = request.headers.get("content-type", "").lower()

    if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
        form = await request.form()
        parsed, intake_source = parse_sendgrid_webhook(form)
    else:
        try:
            body_json = await request.json()
        except Exception as exc:
            raise ValidationError("Inbound webhook requires valid JSON or multipart form data") from exc
        if not isinstance(body_json, dict):
            raise ValidationError("Inbound webhook JSON body must be an object")
        if (provider or "").lower() == "postmark":
            parsed, intake_source = parse_postmark_webhook(body_json)
        else:
            parsed, intake_source = parse_generic_webhook(body_json)

    workspace_hint = workspace or request.headers.get("X-Workspace-Slug")
    org = await resolve_webhook_organization(
        db,
        workspace_slug=workspace_hint,
        recipient_email=parsed.recipient_email,
    )

    if parsed.external_message_id:
        existing_res = await db.execute(
            select(EmailRecord).where(
                EmailRecord.organization_id == org.id,
                EmailRecord.external_message_id == parsed.external_message_id,
            )
        )
        existing = existing_res.scalar_one_or_none()
        if existing is not None:
            return {
                "ingested": True,
                "duplicate": True,
                "organization_id": str(org.id),
                "email_id": str(existing.id),
                "auto_send_executed": False,
            }

    result = await service.analyze_email(
        db,
        parsed,
        user_id=None,
        organization_id=org.id,
        intake_source=intake_source,
    )
    return {
        "ingested": True,
        "duplicate": False,
        "organization_id": str(org.id),
        "workspace_slug": org.slug,
        "intake_source": intake_source,
        "email": EmailRecordRead.model_validate(result["email"]).model_dump(mode="json"),
        "classification": EmailClassificationRead.model_validate(result["classification"]).model_dump(
            mode="json"
        ),
        "draft": EmailDraftRead.model_validate(result["draft"]).model_dump(mode="json"),
        "auto_send_executed": False,
    }


@router.get("/stats")
async def get_email_stats(
    db: AsyncSession = Depends(get_db),
    _current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """Return Email Assistant queue metrics and per-category consecutive approval streaks."""
    return await service.get_stats(db, organization_id=current_org.id)


@router.get("")
@router.get("/")
async def list_emails(
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """List processed emails with latest classification, latest draft, and queue stats."""
    stmt = (
        select(EmailRecord)
        .where(EmailRecord.organization_id == current_org.id)
        .options(
            selectinload(EmailRecord.classifications),
            selectinload(EmailRecord.drafts),
        )
        .order_by(EmailRecord.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    if status:
        stmt = stmt.where(EmailRecord.status == status.strip().lower())

    res = await db.execute(stmt)
    records = list(res.scalars().all())
    stats = await service.get_stats(db, organization_id=current_org.id)
    return {
        "items": [_serialize_email_summary(rec) for rec in records],
        "stats": stats,
    }


@router.get("/{email_id}")
async def get_email_detail(
    email_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
) -> dict[str, Any]:
    """Return full details for a single email, including drafts, approvals, and feedback."""
    stmt = (
        select(EmailRecord)
        .where(EmailRecord.id == email_id, EmailRecord.organization_id == current_org.id)
        .options(
            selectinload(EmailRecord.classifications),
            selectinload(EmailRecord.drafts),
            selectinload(EmailRecord.approvals),
            selectinload(EmailRecord.feedback_entries),
        )
    )
    res = await db.execute(stmt)
    record = res.scalar_one_or_none()
    if record is None:
        raise NotFoundError(f"Email '{email_id}' not found")

    summary = _serialize_email_summary(record)
    summary["classifications"] = [
        EmailClassificationRead.model_validate(c).model_dump(mode="json")
        for c in record.classifications
    ]
    summary["drafts"] = [
        EmailDraftRead.model_validate(d).model_dump(mode="json") for d in record.drafts
    ]
    summary["approvals"] = [
        EmailApprovalRead.model_validate(a).model_dump(mode="json") for a in record.approvals
    ]
    summary["feedback_entries"] = [
        EmailFeedbackRead.model_validate(f).model_dump(mode="json") for f in record.feedback_entries
    ]
    return summary


@router.put("/{email_id}/draft")
async def edit_email_draft(
    email_id: uuid.UUID,
    payload: DraftEditRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """Edit the current email reply draft and re-run grounding/promise validation."""
    result = await service.edit_draft(
        db,
        email_id,
        subject=payload.subject,
        body=payload.body,
        user_id=current_user.id if current_user else None,
    )
    return {
        "draft": EmailDraftRead.model_validate(result["draft"]).model_dump(mode="json"),
        "diff": result["diff"],
        "validation": result["validation"],
    }


@router.post("/{email_id}/approve")
async def approve_email_draft(
    email_id: uuid.UUID,
    payload: Optional[ApprovalDecisionRequest] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """Human-approve an email draft and update consecutive category approval count (never auto-sends)."""
    req = payload or ApprovalDecisionRequest()
    result = await service.approve_draft(
        db,
        email_id,
        draft_id=req.draft_id,
        reviewer_id=current_user.id if current_user else None,
        notes=req.notes,
    )
    return {
        "approval": EmailApprovalRead.model_validate(result["approval"]).model_dump(mode="json"),
        "draft": EmailDraftRead.model_validate(result["draft"]).model_dump(mode="json"),
        "category": result["category"],
        "consecutive_approval_count": result["consecutive_approval_count"],
        "consecutive_threshold": result["consecutive_threshold"],
        "threshold_reached": result["threshold_reached"],
        "auto_send_executed": result["auto_send_executed"],
    }


@router.post("/{email_id}/reject")
async def reject_email_draft(
    email_id: uuid.UUID,
    payload: Optional[ApprovalDecisionRequest] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """Reject an email draft and reset the category's consecutive approval streak."""
    req = payload or ApprovalDecisionRequest()
    result = await service.reject_draft(
        db,
        email_id,
        draft_id=req.draft_id,
        reviewer_id=current_user.id if current_user else None,
        notes=req.notes,
    )
    return {
        "approval": EmailApprovalRead.model_validate(result["approval"]).model_dump(mode="json"),
        "draft": EmailDraftRead.model_validate(result["draft"]).model_dump(mode="json"),
        "category": result["category"],
        "consecutive_approval_count": result["consecutive_approval_count"],
    }


@router.post("/{email_id}/regenerate")
async def regenerate_email_draft(
    email_id: uuid.UUID,
    payload: Optional[RegenerateDraftRequest] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """Regenerate a new AI draft version using Knowledge Brain evidence and optional instructions."""
    req = payload or RegenerateDraftRequest()
    result = await service.regenerate_draft(
        db,
        email_id,
        instructions=req.instructions,
        user_id=current_user.id if current_user else None,
    )
    return {
        "draft": EmailDraftRead.model_validate(result["draft"]).model_dump(mode="json"),
        "validation": result["validation"],
        "auto_send_executed": result["auto_send_executed"],
    }


@router.post("/{email_id}/escalate")
async def escalate_email(
    email_id: uuid.UUID,
    payload: EscalateEmailRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """Escalate an email to human specialist review and create an Escalation record."""
    result = await service.escalate_email(
        db,
        email_id,
        reason=payload.reason,
        severity=payload.severity,
        user_id=current_user.id if current_user else None,
    )
    esc = result["escalation"]
    return {
        "escalation": {
            "id": str(esc.id),
            "source_entity_type": esc.source_entity_type,
            "source_entity_id": esc.source_entity_id,
            "reason": esc.reason,
            "severity": esc.severity,
            "status": esc.status,
            "created_at": esc.created_at.isoformat() if esc.created_at else None,
        },
        "email": EmailRecordRead.model_validate(result["email"]).model_dump(mode="json"),
    }


@router.post("/{email_id}/feedback")
async def submit_email_feedback(
    email_id: uuid.UUID,
    payload: EmailFeedbackCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    service: EmailAssistantService = Depends(_get_email_service),
) -> dict[str, Any]:
    """Record consultant feedback rating and optional edit diff for an email draft."""
    fb = await service.record_feedback(
        db,
        email_id,
        draft_id=payload.draft_id,
        rating=payload.rating,
        edited_diff=payload.edited_diff,
        comment=payload.comment,
        user_id=current_user.id if current_user else None,
    )
    return {
        "feedback": EmailFeedbackRead.model_validate(fb).model_dump(mode="json"),
    }
