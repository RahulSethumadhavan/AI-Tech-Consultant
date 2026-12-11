"""Authentication router: login, dev-login, and current user profile."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import AuthenticationError, AuthorizationError
from app.core.security import (
    create_access_token,
    ensure_default_consultant,
    get_current_user,
    verify_password,
)
from app.models.user import User
from app.schemas.common import LoginRequest, TokenResponse, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_token_response(user: User) -> TokenResponse:
    token = create_access_token(
        str(user.id),
        extra_claims={"email": user.email, "role": user.role},
    )
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in_minutes=settings.JWT_EXPIRE_MINUTES,
        user=UserRead.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate a user with email and password and return a JWT Bearer token."""
    result = await db.execute(select(User).where(User.email == payload.email.lower().strip()))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise AuthenticationError("Invalid email or password")
    if not user.is_active:
        raise AuthenticationError("User account is inactive")

    return _issue_token_response(user)


@router.post("/dev-login", response_model=TokenResponse)
async def dev_login(db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """Development-only quick login returning a JWT for the seeded default consultant."""
    if not settings.ENABLE_DEV_LOGIN or settings.ENVIRONMENT.lower() not in {
        "development",
        "dev",
        "local",
        "test",
    }:
        raise AuthorizationError("Dev login is disabled in this environment")

    user = await ensure_default_consultant(db)
    return _issue_token_response(user)


@router.get("/me", response_model=UserRead)
async def read_current_user(current_user: User = Depends(get_current_user)) -> UserRead:
    """Return the currently authenticated user profile."""
    return UserRead.model_validate(current_user)
