"""Shared pytest fixtures for backend unit and API tests."""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.security import hash_password
from app.models.user import User


@pytest.fixture
def sample_user() -> User:
    now = datetime.now(timezone.utc)
    return User(
        id=uuid.uuid4(),
        email="consultant@aitech.dev",
        full_name="Lead Tech Consultant",
        hashed_password=hash_password("consultant-dev-2026"),
        role="admin",
        is_active=True,
        created_at=now,
        updated_at=now,
    )


@pytest.fixture
def mock_async_db() -> AsyncMock:
    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    return session
