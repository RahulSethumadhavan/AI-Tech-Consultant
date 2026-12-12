"""Meeting-to-Scope API router: transcript ingestion, feasibility, PERT, baseline lock, diff, and export."""

import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field, ValidationError as PydanticValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.errors import NotFoundError, ValidationError
from app.core.security import get_current_organization, get_optional_user, sanitize_filename
from app.models.organization import Organization
from app.models.scope import Project, ScopeChange, ScopeShareLink, ScopeVersion
from app.models.user import User
from app.schemas.workflows import (
    EstimateRead,
    MeetingCreate,
    MeetingRead,
    ProjectRead,
    RequirementRead,
    ScopeChangeRead,
    ScopeShareLinkCreate,
    ScopeShareLinkRead,
    ScopeVersionRead,
)
from app.services.scope.agent import (
    ScopeAgentService,
    parse_transcript_bytes,
    parse_transcript_segments,
)
from app.services.scope.exporter import export_scope_to_docx, export_scope_to_pdf

router = APIRouter(prefix="/scope", tags=["scope"])


class MeetingIngestJSON(MeetingCreate):
    project_name: Optional[str] = Field(default=None, max_length=255)
    client_name: Optional[str] = Field(default=None, max_length=255)
    hourly_rate: Optional[float] = Field(default=None, gt=0.0)


class ApproveBaselineRequest(BaseModel):
    allow_overwrite: bool = False
    authorization_reason: Optional[str] = None


class CompareTranscriptJSON(BaseModel):
    title: str = Field(default="Follow-up Discovery Call", min_length=1, max_length=512)
    transcript_text: str = Field(min_length=1)
    base_version_id: Optional[uuid.UUID] = None
    hourly_rate: Optional[float] = Field(default=None, gt=0.0)


def _get_scope_service() -> ScopeAgentService:
    return ScopeAgentService()


def _parse_optional_uuid(raw: Optional[str], field_name: str) -> Optional[uuid.UUID]:
    if not raw or not raw.strip():
        return None
    try:
        return uuid.UUID(raw.strip())
    except ValueError as exc:
        raise ValidationError(f"Invalid UUID for '{field_name}'") from exc


def _parse_optional_float(raw: Optional[str], field_name: str) -> Optional[float]:
    if not raw or not raw.strip():
        return None
    try:
        val = float(raw.strip())
    except ValueError as exc:
        raise ValidationError(f"Invalid numeric value for '{field_name}'") from exc
    if val <= 0:
        raise ValidationError(f"'{field_name}' must be greater than 0")
    return val


@router.post("/meetings")
async def ingest_meeting(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
    service: ScopeAgentService = Depends(_get_scope_service),
) -> dict[str, Any]:
    """Ingest a meeting transcript (JSON or multipart .txt/.md/.docx/.pdf) and produce a ScopeVersion."""
    content_type = request.headers.get("content-type", "").lower()
    if "multipart/form-data" in content_type:
        form = await request.form()
        uploaded = form.get("file")
        if uploaded is None or not hasattr(uploaded, "read"):
            raise ValidationError("Multipart request must include a transcript 'file'")
        raw_bytes = await uploaded.read()
        filename = getattr(uploaded, "filename", None) or "transcript.txt"
        transcript_text = parse_transcript_bytes(raw_bytes, filename=filename)
        title = str(form.get("title") or filename).strip()
        project_id = _parse_optional_uuid(
            str(form.get("project_id")) if form.get("project_id") else None,
            "project_id",
        )
        project_name = str(form.get("project_name")).strip() if form.get("project_name") else None
        client_name = str(form.get("client_name")).strip() if form.get("client_name") else None
        hourly_rate = _parse_optional_float(
            str(form.get("hourly_rate")) if form.get("hourly_rate") else None,
            "hourly_rate",
        )
        participants = None
        meeting_date = None
        source_file_path = filename
    else:
        try:
            body_json = await request.json()
            payload = MeetingIngestJSON.model_validate(body_json)
        except (ValueError, PydanticValidationError) as exc:
            raise ValidationError(f"Invalid meeting payload: {exc}") from exc
        transcript_text = payload.transcript_text
        title = payload.title
        project_id = payload.project_id
        project_name = payload.project_name
        client_name = payload.client_name
        hourly_rate = payload.hourly_rate
        participants = payload.participants_json
        meeting_date = payload.meeting_date
        source_file_path = None

    result = await service.ingest_meeting_and_scope(
        db,
        title=title,
        transcript_text=transcript_text,
        project_id=project_id,
        project_name=project_name,
        client_name=client_name,
        meeting_date=meeting_date,
        participants=participants,
        hourly_rate=hourly_rate,
        source_file_path=source_file_path,
        user_id=current_user.id if current_user else None,
        organization_id=current_org.id,
    )

    return {
        "project": ProjectRead.model_validate(result["project"]).model_dump(mode="json"),
        "meeting": MeetingRead.model_validate(result["meeting"]).model_dump(mode="json"),
        "requirements": [
            RequirementRead.model_validate(r).model_dump(mode="json") for r in result["requirements"]
        ],
        "estimate": EstimateRead.model_validate(result["estimate"]).model_dump(mode="json"),
        "scope_version": ScopeVersionRead.model_validate(result["scope_version"]).model_dump(
            mode="json"
        ),
        "analysis": result["analysis"],
    }


@router.get("/projects")
async def list_projects(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
) -> dict[str, Any]:
    """List consulting projects with requirement and scope version counts."""
    stmt = (
        select(Project)
        .where(Project.organization_id == current_org.id)
        .options(
            selectinload(Project.requirements),
            selectinload(Project.scope_versions),
        )
        .order_by(Project.updated_at.desc())
        .offset(offset)
        .limit(limit)
    )
    res = await db.execute(stmt)
    projects = list(res.scalars().all())
    return {
        "items": [
            {
                **ProjectRead.model_validate(p).model_dump(mode="json"),
                "requirements_count": len(p.requirements),
                "versions_count": len(p.scope_versions),
                "latest_version": (
                    ScopeVersionRead.model_validate(p.scope_versions[-1]).model_dump(mode="json")
                    if p.scope_versions
                    else None
                ),
            }
            for p in projects
        ]
    }


@router.get("/current")
async def get_current_scope_workspace(
    db: AsyncSession = Depends(get_db),
    _current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
) -> dict[str, Any]:
    """Return the latest active project workspace formatted for the frontend Scope view."""
    stmt = (
        select(Project)
        .where(Project.organization_id == current_org.id)
        .options(
            selectinload(Project.meetings),
            selectinload(Project.requirements),
            selectinload(Project.estimates),
            selectinload(Project.scope_versions),
        )
        .order_by(Project.updated_at.desc())
        .limit(1)
    )
    res = await db.execute(stmt)
    project = res.scalar_one_or_none()
    if project is None:
        return {
            "projectId": "",
            "projectName": "No Active Scope Project",
            "clientName": "",
            "meetingDate": datetime.now(timezone.utc).date().isoformat(),
            "baselineLocked": False,
            "baselineVersion": "v0.0-empty",
            "transcriptSegments": [],
            "requirements": [],
            "estimateItems": [],
            "diffItems": [],
            "proposalMarkdown": "",
        }

    latest_version = project.scope_versions[-1] if project.scope_versions else None
    snapshot: dict[str, Any] = dict(latest_version.snapshot_json or {}) if latest_version else {}
    latest_meeting = project.meetings[-1] if project.meetings else None
    latest_estimate = project.estimates[-1] if project.estimates else None

    changes_stmt = (
        select(ScopeChange)
        .where(ScopeChange.project_id == project.id)
        .order_by(ScopeChange.created_at.desc())
    )
    changes_res = await db.execute(changes_stmt)
    scope_changes = list(changes_res.scalars().all())

    category_labels = {
        "confirmed": "Confirmed",
        "ai_interpretation": "AI Interpretation",
        "assumption": "Assumption",
        "missing_info": "Missing Info",
    }
    feasibility_labels = {
        "existing_config": "Feasible",
        "existing_with_limitations": "Partial",
        "custom_development": "Risk",
        "requires_clarification": "Partial",
    }

    req_source = list(snapshot.get("requirements") or [])
    if not req_source and project.requirements:
        req_source = [
            {
                "id": str(r.id),
                "code": r.code,
                "title": r.title,
                "category": r.category,
                "priority": r.priority,
                "feasibility_status": r.feasibility_status,
                "feasibility_notes": r.feasibility_notes or "",
                "supporting_citations": r.supporting_citations_json or [],
            }
            for r in project.requirements
        ]

    ui_requirements = [
        {
            "id": str(req.get("id") or req.get("code") or idx),
            "code": req.get("code", f"REQ-{idx:03d}"),
            "title": req.get("title", ""),
            "classification": category_labels.get(
                str(req.get("category", "")).lower(), "AI Interpretation"
            ),
            "priority": str(req.get("priority", "must")).capitalize(),
            "feasibility": feasibility_labels.get(
                str(req.get("feasibility_status", "")).lower(), "Partial"
            ),
            "feasibilityNote": req.get("feasibility_notes") or "",
            "owner": req.get("owner") or "Consultant",
        }
        for idx, req in enumerate(req_source, start=1)
    ]

    breakdown = (
        list(latest_estimate.breakdown_json or [])
        if latest_estimate is not None
        else list((snapshot.get("estimate") or {}).get("breakdown") or [])
    )
    default_rate = latest_estimate.hourly_rate if latest_estimate and latest_estimate.hourly_rate else 175.0
    ui_estimate_items = [
        {
            "workstream": item.get("workstream", "Workstream"),
            "optimisticHours": float(item.get("optimistic_hours", 0.0)),
            "mostLikelyHours": float(item.get("likely_hours", 0.0)),
            "pessimisticHours": float(item.get("pessimistic_hours", 0.0)),
            "expectedHours": float(item.get("expected_hours", 0.0)),
            "hourlyRate": float(item.get("hourly_rate") or default_rate),
        }
        for item in breakdown
    ]

    ui_diff_items = [
        {
            "id": str(ch.id),
            "code": ch.entity_ref,
            "title": (ch.details_json or {}).get("title") or ch.summary,
            "changeType": ch.change_type.replace("_", " ").title(),
            "previousValue": (ch.details_json or {}).get("previous_value"),
            "currentValue": (ch.details_json or {}).get("current_value"),
            "hoursDelta": float((ch.details_json or {}).get("hours_delta") or 0.0),
        }
        for ch in scope_changes
    ]

    transcript_segments = list(snapshot.get("transcript_segments") or [])
    if not transcript_segments and latest_meeting is not None:
        transcript_segments = parse_transcript_segments(latest_meeting.transcript_text)

    return {
        "projectId": str(project.id),
        "projectName": project.name,
        "clientName": project.client_name or "",
        "meetingDate": (
            latest_meeting.meeting_date.date().isoformat()
            if latest_meeting and latest_meeting.meeting_date
            else project.created_at.date().isoformat()
        ),
        "baselineLocked": bool(latest_version.is_locked) if latest_version else False,
        "baselineVersion": latest_version.label if latest_version else "v1.0-draft",
        "baselineVersionId": str(latest_version.id) if latest_version else None,
        "transcriptSegments": transcript_segments,
        "requirements": ui_requirements,
        "estimateItems": ui_estimate_items,
        "diffItems": ui_diff_items,
        "proposalMarkdown": (latest_version.proposal_markdown or "") if latest_version else "",
    }


@router.get("/projects/{project_id}")
async def get_project_detail(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
) -> dict[str, Any]:
    """Return full project scope details, meetings, requirements, estimates, versions, and diffs."""
    stmt = (
        select(Project)
        .where(Project.id == project_id, Project.organization_id == current_org.id)
        .options(
            selectinload(Project.meetings),
            selectinload(Project.requirements),
            selectinload(Project.estimates),
            selectinload(Project.scope_versions),
        )
    )
    res = await db.execute(stmt)
    project = res.scalar_one_or_none()
    if project is None:
        raise NotFoundError(f"Project '{project_id}' not found")

    changes_res = await db.execute(
        select(ScopeChange)
        .where(ScopeChange.project_id == project_id)
        .order_by(ScopeChange.created_at.desc())
    )
    changes = list(changes_res.scalars().all())

    return {
        "project": ProjectRead.model_validate(project).model_dump(mode="json"),
        "meetings": [MeetingRead.model_validate(m).model_dump(mode="json") for m in project.meetings],
        "requirements": [
            RequirementRead.model_validate(r).model_dump(mode="json") for r in project.requirements
        ],
        "estimates": [EstimateRead.model_validate(e).model_dump(mode="json") for e in project.estimates],
        "scope_versions": [
            ScopeVersionRead.model_validate(v).model_dump(mode="json")
            for v in project.scope_versions
        ],
        "scope_changes": [
            ScopeChangeRead.model_validate(c).model_dump(mode="json") for c in changes
        ],
    }


@router.post("/projects/{project_id}/versions/{version_id}/approve")
async def approve_scope_version(
    project_id: uuid.UUID,
    version_id: uuid.UUID,
    payload: Optional[ApproveBaselineRequest] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    service: ScopeAgentService = Depends(_get_scope_service),
) -> dict[str, Any]:
    """Lock a ScopeVersion baseline. Rejects overwriting an already-locked baseline unless authorized."""
    req = payload or ApproveBaselineRequest()
    result = await service.approve_scope_version(
        db,
        project_id,
        version_id,
        user_id=current_user.id if current_user else None,
        allow_overwrite=req.allow_overwrite,
        authorization_reason=req.authorization_reason,
    )
    return {
        "project": ProjectRead.model_validate(result["project"]).model_dump(mode="json"),
        "scope_version": ScopeVersionRead.model_validate(result["scope_version"]).model_dump(
            mode="json"
        ),
    }


@router.post("/projects/{project_id}/compare")
async def compare_followup_transcript(
    project_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    service: ScopeAgentService = Depends(_get_scope_service),
) -> dict[str, Any]:
    """Compare a follow-up transcript against a baseline ScopeVersion and produce a revised ScopeVersion."""
    content_type = request.headers.get("content-type", "").lower()
    if "multipart/form-data" in content_type:
        form = await request.form()
        uploaded = form.get("file")
        if uploaded is None or not hasattr(uploaded, "read"):
            raise ValidationError("Multipart request must include a transcript 'file'")
        raw_bytes = await uploaded.read()
        filename = getattr(uploaded, "filename", None) or "followup.txt"
        transcript_text = parse_transcript_bytes(raw_bytes, filename=filename)
        title = str(form.get("title") or f"Follow-up: {filename}").strip()
        base_version_id = _parse_optional_uuid(
            str(form.get("base_version_id")) if form.get("base_version_id") else None,
            "base_version_id",
        )
        hourly_rate = _parse_optional_float(
            str(form.get("hourly_rate")) if form.get("hourly_rate") else None,
            "hourly_rate",
        )
    else:
        try:
            body_json = await request.json()
            payload = CompareTranscriptJSON.model_validate(body_json)
        except (ValueError, PydanticValidationError) as exc:
            raise ValidationError(f"Invalid comparison payload: {exc}") from exc
        transcript_text = payload.transcript_text
        title = payload.title
        base_version_id = payload.base_version_id
        hourly_rate = payload.hourly_rate

    result = await service.compare_followup_transcript(
        db,
        project_id,
        title=title,
        transcript_text=transcript_text,
        base_version_id=base_version_id,
        hourly_rate=hourly_rate,
        user_id=current_user.id if current_user else None,
    )
    return {
        "baseline_version_id": str(result["baseline_version_id"]),
        "scope_version": ScopeVersionRead.model_validate(result["scope_version"]).model_dump(
            mode="json"
        ),
        "estimate": EstimateRead.model_validate(result["estimate"]).model_dump(mode="json"),
        "changes": [
            ScopeChangeRead.model_validate(c).model_dump(mode="json") for c in result["changes"]
        ],
        "effort_delta": result["effort_delta"],
    }


@router.get("/projects/{project_id}/versions/{version_id}/export")
async def export_scope_version(
    project_id: uuid.UUID,
    version_id: uuid.UUID,
    format: str = Query(default="docx", pattern="^(docx|pdf)$"),
    db: AsyncSession = Depends(get_db),
    _current_user: Optional[User] = Depends(get_optional_user),
) -> Response:
    """Export a ScopeVersion as a real downloadable DOCX or PDF proposal document."""
    proj_res = await db.execute(select(Project).where(Project.id == project_id))
    project = proj_res.scalar_one_or_none()
    if project is None:
        raise NotFoundError(f"Project '{project_id}' not found")

    ver_res = await db.execute(
        select(ScopeVersion).where(
            ScopeVersion.id == version_id,
            ScopeVersion.project_id == project_id,
        )
    )
    version = ver_res.scalar_one_or_none()
    if version is None:
        raise NotFoundError(f"Scope version '{version_id}' not found")

    safe_slug = sanitize_filename(f"{project.name}_{version.label}".replace(" ", "_"))
    if format == "pdf":
        content = export_scope_to_pdf(version, project=project)
        return Response(
            content=content,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_slug}.pdf"'},
        )

    content = export_scope_to_docx(version, project=project)
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{safe_slug}.docx"'},
    )


# --- Live Proposal Sharing (Task 3) ---


@router.post("/projects/{project_id}/versions/{version_id}/share")
async def create_scope_share_link(
    project_id: uuid.UUID,
    version_id: uuid.UUID,
    payload: Optional[ScopeShareLinkCreate] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
) -> dict[str, Any]:
    """Create a read-only shareable link for a LOCKED ScopeVersion baseline."""
    proj = (
        await db.execute(
            select(Project).where(
                Project.id == project_id, Project.organization_id == current_org.id
            )
        )
    ).scalar_one_or_none()
    if proj is None:
        raise NotFoundError(f"Project '{project_id}' not found")

    version = (
        await db.execute(
            select(ScopeVersion).where(
                ScopeVersion.id == version_id,
                ScopeVersion.project_id == project_id,
            )
        )
    ).scalar_one_or_none()
    if version is None:
        raise NotFoundError(f"Scope version '{version_id}' not found")

    if not version.is_locked:
        raise ValidationError(
            "Only locked scope baselines can be shared with clients. Lock the baseline first."
        )

    req = payload or ScopeShareLinkCreate()
    expires_at = (
        datetime.now(timezone.utc) + timedelta(days=req.expires_in_days)
        if req.expires_in_days
        else None
    )
    share = ScopeShareLink(
        project_id=project_id,
        scope_version_id=version_id,
        organization_id=current_org.id,
        token=secrets.token_urlsafe(32),
        created_by=current_user.id if current_user else None,
        expires_at=expires_at,
        is_revoked=False,
        view_count=0,
    )
    db.add(share)
    await db.commit()
    await db.refresh(share)
    return {
        "share": ScopeShareLinkRead.model_validate(share).model_dump(mode="json"),
        "share_path": f"/share/{share.token}",
        "version_label": version.label,
    }


@router.get("/projects/{project_id}/shares")
async def list_scope_share_links(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
) -> dict[str, Any]:
    """List shareable links created for a project's locked scope baselines."""
    proj = (
        await db.execute(
            select(Project).where(
                Project.id == project_id, Project.organization_id == current_org.id
            )
        )
    ).scalar_one_or_none()
    if proj is None:
        raise NotFoundError(f"Project '{project_id}' not found")

    links = (
        await db.execute(
            select(ScopeShareLink)
            .where(ScopeShareLink.project_id == project_id)
            .order_by(ScopeShareLink.created_at.desc())
        )
    ).scalars().all()
    return {
        "items": [
            {
                **ScopeShareLinkRead.model_validate(link).model_dump(mode="json"),
                "share_path": f"/share/{link.token}",
            }
            for link in links
        ]
    }


@router.delete("/projects/{project_id}/shares/{share_id}")
async def revoke_scope_share_link(
    project_id: uuid.UUID,
    share_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _current_user: Optional[User] = Depends(get_optional_user),
    current_org: Organization = Depends(get_current_organization),
) -> dict[str, Any]:
    """Revoke an active shareable proposal link."""
    link = (
        await db.execute(
            select(ScopeShareLink).where(
                ScopeShareLink.id == share_id,
                ScopeShareLink.project_id == project_id,
                ScopeShareLink.organization_id == current_org.id,
            )
        )
    ).scalar_one_or_none()
    if link is None:
        raise NotFoundError(f"Share link '{share_id}' not found")

    link.is_revoked = True
    await db.commit()
    return {"revoked": True, "id": str(share_id)}


@router.get("/shared/{token}")
async def get_shared_proposal(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Public read-only endpoint returning a locked scope baseline for client review."""
    link = (
        await db.execute(select(ScopeShareLink).where(ScopeShareLink.token == token))
    ).scalar_one_or_none()
    if link is None or link.is_revoked:
        raise NotFoundError("Shared proposal link is invalid or has been revoked")

    now = datetime.now(timezone.utc)
    if link.expires_at is not None:
        exp = link.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp < now:
            raise NotFoundError("Shared proposal link has expired")

    version = (
        await db.execute(
            select(ScopeVersion).where(ScopeVersion.id == link.scope_version_id)
        )
    ).scalar_one_or_none()
    project = (
        await db.execute(select(Project).where(Project.id == link.project_id))
    ).scalar_one_or_none()
    if version is None or project is None or not version.is_locked:
        raise NotFoundError("Locked scope baseline is no longer available")

    link.view_count = int(link.view_count or 0) + 1
    link.last_viewed_at = now
    await db.commit()

    snapshot = dict(version.snapshot_json or {})
    category_labels = {
        "confirmed": "Confirmed",
        "ai_interpretation": "AI Interpretation",
        "assumption": "Assumption",
        "missing_info": "Missing Info",
    }
    feasibility_labels = {
        "existing_config": "Feasible",
        "existing_with_limitations": "Partial",
        "custom_development": "Risk",
        "requires_clarification": "Partial",
    }

    req_source = list(snapshot.get("requirements") or [])
    ui_requirements = [
        {
            "id": str(req.get("id") or req.get("code") or idx),
            "code": req.get("code", f"REQ-{idx:03d}"),
            "title": req.get("title", ""),
            "classification": category_labels.get(
                str(req.get("category", "")).lower(), "AI Interpretation"
            ),
            "priority": str(req.get("priority", "must")).capitalize(),
            "feasibility": feasibility_labels.get(
                str(req.get("feasibility_status", "")).lower(), "Partial"
            ),
            "feasibilityNote": req.get("feasibility_notes") or "",
        }
        for idx, req in enumerate(req_source, start=1)
    ]

    est_snapshot = snapshot.get("estimate") or {}
    breakdown = list(est_snapshot.get("breakdown") or [])
    default_rate = float(est_snapshot.get("hourly_rate") or 175.0)
    ui_estimate_items = [
        {
            "workstream": item.get("workstream", "Workstream"),
            "optimisticHours": float(item.get("optimistic_hours", 0.0)),
            "mostLikelyHours": float(item.get("likely_hours", 0.0)),
            "pessimisticHours": float(item.get("pessimistic_hours", 0.0)),
            "expectedHours": float(item.get("expected_hours", 0.0)),
            "hourlyRate": float(item.get("hourly_rate") or default_rate),
        }
        for item in breakdown
    ]

    return {
        "projectName": project.name,
        "clientName": project.client_name or "",
        "versionLabel": version.label,
        "lockedAt": version.locked_at.isoformat() if version.locked_at else None,
        "requirements": ui_requirements,
        "estimateItems": ui_estimate_items,
        "proposalMarkdown": version.proposal_markdown or "",
        "viewCount": link.view_count,
        "expiresAt": link.expires_at.isoformat() if link.expires_at else None,
    }
