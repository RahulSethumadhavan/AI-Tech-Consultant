"""API endpoint tests for /health, /auth/*, and /settings/providers*."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app


def test_health_endpoint_reports_db_and_provider_status() -> None:
    fake_db = {
        "connected": True,
        "pgvector_installed": True,
        "pgvector_version": "0.8.0",
        "error": None,
    }
    with patch("app.api.v1.health.check_database_health", new=AsyncMock(return_value=fake_db)):
        with TestClient(app) as client:
            resp = client.get("/api/v1/health")

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"]["pgvector_installed"] is True
    assert "gemini" in data["providers"]
    assert "groq" in data["providers"]
    assert "X-Request-ID" in resp.headers


def test_auth_login_and_me_flow(sample_user) -> None:
    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=SimpleNamespace(scalar_one_or_none=lambda: sample_user)
    )

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            login_resp = client.post(
                "/api/v1/auth/login",
                json={"email": sample_user.email, "password": "consultant-dev-2026"},
            )
            assert login_resp.status_code == 200
            token_data = login_resp.json()
            assert token_data["token_type"] == "bearer"
            assert token_data["user"]["email"] == sample_user.email

            me_resp = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token_data['access_token']}"},
            )
            assert me_resp.status_code == 200
            assert me_resp.json()["email"] == sample_user.email

            bad_login = client.post(
                "/api/v1/auth/login",
                json={"email": sample_user.email, "password": "wrong-password"},
            )
            assert bad_login.status_code == 401
            assert bad_login.json()["error"]["code"] == "authentication_error"
    finally:
        app.dependency_overrides.clear()


def test_auth_dev_login_issues_token(sample_user) -> None:
    mock_session = AsyncMock()

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with patch(
            "app.api.v1.auth.ensure_default_consultant",
            new=AsyncMock(return_value=sample_user),
        ):
            with TestClient(app) as client:
                resp = client.post("/api/v1/auth/dev-login")
        assert resp.status_code == 200
        assert resp.json()["access_token"]
    finally:
        app.dependency_overrides.clear()


def test_settings_providers_and_check_endpoints() -> None:
    with TestClient(app) as client:
        get_resp = client.get("/api/v1/settings/providers")
        assert get_resp.status_code == 200
        payload = get_resp.json()
        assert payload["embedding_dimension"] == 384
        assert "email_classify" in payload["routing_table"]

        check_resp = client.post("/api/v1/settings/providers/check?live=false")
        assert check_resp.status_code == 200
        assert check_resp.json()["gemini"]["provider"] == "gemini"
        assert check_resp.json()["groq"]["provider"] == "groq"
