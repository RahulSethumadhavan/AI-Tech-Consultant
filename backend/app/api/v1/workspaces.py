"""Multi-tenant Workspaces API router: list, create, and configure client organizations."""

import re
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.errors import AuthorizationError, NotFoundError, ValidationError
from app.core.security import (
    ensure_default_organization,
    get_current_user,
    get_optional_user,
)
from app.models.collection import Collection
from app.models.organization import Organization, OrganizationMember
from app.models.user import User
from app.schemas.common import OrganizationCreate, OrganizationRead, OrganizationUpdate

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9-]+")


def _slugify(value: str) -> str:
    slug = _SLUG_CLEAN_RE.sub("-", value.strip().lower()).strip("-")
    if not slug:
        raise ValidationError("Workspace slug cannot be empty")
    return slug[:120]


@router.get("", response_model=list[OrganizationRead])
@router.get("/", response_model=list[OrganizationRead])
async def list_workspaces(
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> list[OrganizationRead]:
    """List workspaces accessible to the current user (or default workspace in dev mode)."""
    if current_user is not None:
        stmt = (
            select(Organization)
            .join(OrganizationMember, OrganizationMember.organization_id == Organization.id)
            .where(OrganizationMember.user_id == current_user.id)
            .order_by(Organization.is_default.desc(), Organization.created_at.asc())
        )
        orgs = list((await db.execute(stmt)).scalars().all())
        if not orgs:
            default_org = await ensure_default_organization(db, owner_user=current_user)
            await db.commit()
            orgs = [default_org]
        return [OrganizationRead.model_validate(o) for o in orgs]

    orgs = list(
        (await db.execute(select(Organization).order_by(Organization.is_default.desc(), Organization.created_at.asc())))
        .scalars()
        .all()
    )
    if not orgs:
        default_org = await ensure_default_organization(db)
        await db.commit()
        orgs = [default_org]
    return [OrganizationRead.model_validate(o) for o in orgs]


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
@router.post("/", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
async def create_workspace(
    payload: OrganizationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
) -> OrganizationRead:
    """Create a new multi-tenant client workspace with its own default Knowledge Base collection."""
    slug = _slugify(payload.slug or payload.name)
    existing = (
        await db.execute(select(Organization).where(Organization.slug == slug))
    ).scalar_one_or_none()
    if existing is not None:
        raise ValidationError(f"Workspace slug '{slug}' already exists")

    inbound_email = payload.inbound_email_address.lower().strip() if payload.inbound_email_address else None
    if inbound_email:
        email_dup = (
            await db.execute(
                select(Organization).where(Organization.inbound_email_address == inbound_email)
            )
        ).scalar_one_or_none()
        if email_dup is not None:
            raise ValidationError(f"Inbound email '{inbound_email}' is already assigned to another workspace")

    org = Organization(
        name=payload.name.strip(),
        slug=slug,
        inbound_email_address=inbound_email,
        is_default=False,
    )
    db.add(org)
    await db.flush()

    if current_user is not None:
        db.add(
            OrganizationMember(
                organization_id=org.id,
                user_id=current_user.id,
                role="owner",
            )
        )

    db.add(
        Collection(
            name=f"{org.name} Knowledge Base",
            description=f"Primary knowledge repository for {org.name}",
            owner_id=current_user.id if current_user else None,
            organization_id=org.id,
            is_default=True,
        )
    )
    await db.commit()
    await db.refresh(org)
    return OrganizationRead.model_validate(org)


@router.patch("/{organization_id}", response_model=OrganizationRead)
async def update_workspace(
    organization_id: uuid.UUID,
    payload: OrganizationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OrganizationRead:
    """Update workspace display name or dedicated inbound email routing address."""
    org = (
        await db.execute(select(Organization).where(Organization.id == organization_id))
    ).scalar_one_or_none()
    if org is None:
        raise NotFoundError(f"Workspace '{organization_id}' not found")

    member = (
        await db.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org.id,
                OrganizationMember.user_id == current_user.id,
            )
        )
    ).scalar_one_or_none()
    if member is None or member.role not in {"owner", "admin"}:
        raise AuthorizationError("Only workspace owners or admins can update workspace settings")

    if payload.name is not None:
        org.name = payload.name.strip()
    if payload.inbound_email_address is not None:
        inbound_email = payload.inbound_email_address.lower().strip()
        dup = (
            await db.execute(
                select(Organization).where(
                    Organization.inbound_email_address == inbound_email,
                    Organization.id != org.id,
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise ValidationError(f"Inbound email '{inbound_email}' is already in use")
        org.inbound_email_address = inbound_email

    await db.commit()
    await db.refresh(org)
    return OrganizationRead.model_validate(org)
