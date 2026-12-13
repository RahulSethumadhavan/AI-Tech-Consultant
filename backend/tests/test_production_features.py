"""Tests for Multi-Tenant Workspaces, Inbound Email Webhooks, and Live Proposal Sharing."""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import AuthenticationError, AuthorizationError
from app.core.security import get_current_organization, get_current_user, get_optional_user
from app.main import app
from app.models.email import EmailClassification, EmailDraft, EmailRecord
from app.models.organization import Organization
from app.models.scope import Project, ScopeShareLink, ScopeVersion
from app.services.email.webhook import (
    parse_generic_webhook,
    parse_postmark_webhook,
    parse_sendgrid_webhook,
    verify_inbound_webhook_secret,
)


def test_postmark_and_generic_webhook_parsers() -> None:
    postmark_payload = {
        "FromFull": {"Email": "client@acme.com", "Name": "Alice Client"},
        "ToFull": [{"Email": "intake+acme@inbound.aitech.dev"}],
        "Subject": "SSO SAML Configuration Question",
        "TextBody": "Hi team,\r\n\r\nCan we configure Okta SAML?",
        "MessageID": "pm-msg-12345",
        "Date": "Sat, 12 Dec 2026 10:00:00 +0000",
    }
    parsed_pm, source_pm = parse_postmark_webhook(postmark_payload)
    assert source_pm == "webhook_postmark"
    assert parsed_pm.sender_email == "client@acme.com"
    assert parsed_pm.sender_name == "Alice Client"
    assert parsed_pm.recipient_email == "intake+acme@inbound.aitech.dev"
    assert parsed_pm.external_message_id == "pm-msg-12345"
    assert "Okta SAML" in parsed_pm.raw_body

    generic_payload = {
        "sender_email": "bob@globex.io",
        "sender_name": "Bob",
        "recipient_email": "support@aitech.dev",
        "subject": "API Rate Limit",
        "html_body": "<p>What is our <b>API</b> rate limit?</p>",
        "message_id": "gen-999",
    }
    parsed_gen, source_gen = parse_generic_webhook(generic_payload)
    assert source_gen == "webhook_generic"
    assert parsed_gen.sender_email == "bob@globex.io"
    assert "What is our" in parsed_gen.raw_body
    assert "API" in parsed_gen.raw_body
    assert parsed_gen.external_message_id == "gen-999"


def test_sendgrid_multipart_webhook_parser() -> None:
    form_data = {
        "from": "Jane Doe <jane@example.org>",
        "to": "support@aitech.dev",
        "subject": "Billing Invoice",
        "text": "Please resend our November invoice.",
        "headers": "Message-ID: <sg-msg-777@sendgrid.net>\nFrom: jane@example.org",
    }
    parsed_sg, source_sg = parse_sendgrid_webhook(form_data)
    assert source_sg == "webhook_sendgrid"
    assert parsed_sg.sender_email == "jane@example.org"
    assert parsed_sg.sender_name == "Jane Doe"
    assert parsed_sg.external_message_id == "<sg-msg-777@sendgrid.net>"


def test_verify_inbound_webhook_secret_enforces_token(monkeypatch) -> None:
    monkeypatch.setattr(settings, "INBOUND_EMAIL_WEBHOOK_SECRET", "super-secret-token")
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    bad_req = SimpleNamespace(headers={}, query_params={})
    with pytest.raises(AuthenticationError):
        verify_inbound_webhook_secret(bad_req)  # type: ignore[arg-type]

    good_req = SimpleNamespace(headers={"X-Webhook-Token": "super-secret-token"}, query_params={})
    verify_inbound_webhook_secret(good_req)  # type: ignore[arg-type]


def test_inbound_email_webhook_endpoint_and_idempotency(monkeypatch) -> None:
    monkeypatch.setattr(settings, "INBOUND_EMAIL_WEBHOOK_SECRET", "hook-secret")
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    org = Organization(
        id=uuid.uuid4(),
        name="Acme Corp",
        slug="acme",
        is_default=False,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    now = datetime.now(timezone.utc)
    email_rec = EmailRecord(
        id=uuid.uuid4(),
        organization_id=org.id,
        intake_source="webhook_postmark",
        external_message_id="pm-001",
        sender_email="client@acme.com",
        sender_name="Alice",
        recipient_email="intake+acme@inbound.aitech.dev",
        subject="Need help with SSO",
        raw_body="How do we enable SSO?",
        status="drafted",
        created_at=now,
        updated_at=now,
    )
    cls_rec = EmailClassification(
        id=uuid.uuid4(),
        email_id=email_rec.id,
        category="How-to",
        urgency="medium",
        sentiment="neutral",
        risk_level="low",
        confidence=0.92,
        provider_used="groq",
        model_used="llama-3.3-70b-versatile",
        fallback_used=False,
        created_at=now,
    )
    draft_rec = EmailDraft(
        id=uuid.uuid4(),
        email_id=email_rec.id,
        version=1,
        subject="Re: Need help with SSO",
        body="You can enable SSO in Admin > Security [1].",
        draft_status="ai_generated",
        citations_json=[],
        provider_used="groq",
        model_used="llama-3.3-70b-versatile",
        fallback_used=False,
        created_at=now,
        updated_at=now,
    )

    mock_session = AsyncMock()
    mock_session.execute = AsyncMock(
        return_value=SimpleNamespace(scalar_one_or_none=lambda: None)
    )

    async def override_get_db():
        yield mock_session

    mock_analyze = AsyncMock(
        return_value={
            "email": email_rec,
            "classification": cls_rec,
            "intent": "SSO setup",
            "draft": draft_rec,
            "validation": {"passed": True, "warnings": []},
            "auto_send_executed": False,
        }
    )

    app.dependency_overrides[get_db] = override_get_db
    try:
        with (
            patch(
                "app.api.v1.emails.resolve_webhook_organization",
                new=AsyncMock(return_value=org),
            ),
            patch(
                "app.services.email.assistant.EmailAssistantService.analyze_email",
                new=mock_analyze,
            ),
            TestClient(app) as client,
        ):
            unauth = client.post(
                "/api/v1/emails/webhooks/inbound",
                json={"sender_email": "a@b.com", "subject": "Hi", "body": "Hello"},
            )
            assert unauth.status_code == 401

            resp = client.post(
                "/api/v1/emails/webhooks/inbound?provider=postmark&workspace=acme",
                headers={"X-Webhook-Token": "hook-secret"},
                json={
                    "FromFull": {"Email": "client@acme.com", "Name": "Alice"},
                    "ToFull": [{"Email": "intake+acme@inbound.aitech.dev"}],
                    "Subject": "Need help with SSO",
                    "TextBody": "How do we enable SSO?",
                    "MessageID": "pm-001",
                },
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["ingested"] is True
            assert data["duplicate"] is False
            assert data["workspace_slug"] == "acme"
            assert data["intake_source"] == "webhook_postmark"
            assert data["auto_send_executed"] is False

            # Duplicate delivery should return duplicate=True without re-analyzing
            mock_session.execute = AsyncMock(
                return_value=SimpleNamespace(scalar_one_or_none=lambda: email_rec)
            )
            dup_resp = client.post(
                "/api/v1/emails/webhooks/inbound?provider=postmark&workspace=acme",
                headers={"X-Webhook-Token": "hook-secret"},
                json={
                    "FromFull": {"Email": "client@acme.com", "Name": "Alice"},
                    "Subject": "Need help with SSO",
                    "TextBody": "How do we enable SSO?",
                    "MessageID": "pm-001",
                },
            )
            assert dup_resp.status_code == 200
            assert dup_resp.json()["duplicate"] is True
            assert dup_resp.json()["auto_send_executed"] is False
    finally:
        app.dependency_overrides.clear()


def test_workspace_membership_isolation_rejects_non_member(sample_user) -> None:
    other_org = Organization(
        id=uuid.uuid4(),
        name="Secret Client",
        slug="secret-client",
        is_default=False,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    mock_session = AsyncMock()
    # First execute finds the org; second execute checks OrganizationMember -> None
    mock_session.execute = AsyncMock(
        side_effect=[
            SimpleNamespace(scalar_one_or_none=lambda: other_org),
            SimpleNamespace(scalar_one_or_none=lambda: None),
        ]
    )

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: sample_user
    app.dependency_overrides[get_optional_user] = lambda: sample_user
    try:
        with TestClient(app) as client:
            resp = client.get(
                "/api/v1/emails",
                headers={"X-Organization-Id": str(other_org.id)},
            )
            assert resp.status_code == 403
            assert resp.json()["error"]["code"] == "authorization_error"
    finally:
        app.dependency_overrides.clear()


def test_scope_share_link_requires_locked_baseline_and_serves_readonly(sample_user) -> None:
    now = datetime.now(timezone.utc)
    org = Organization(
        id=uuid.uuid4(),
        name="Default Workspace",
        slug="default",
        is_default=True,
        created_at=now,
        updated_at=now,
    )
    project = Project(
        id=uuid.uuid4(),
        owner_id=sample_user.id,
        organization_id=org.id,
        name="ERP Integration",
        client_name="Acme Corp",
        status="scoped",
        created_at=now,
        updated_at=now,
    )
    draft_version = ScopeVersion(
        id=uuid.uuid4(),
        project_id=project.id,
        version_number=1,
        label="v1.0-draft",
        is_locked=False,
        snapshot_json={},
        proposal_markdown="# Draft",
        created_at=now,
    )
    locked_version = ScopeVersion(
        id=uuid.uuid4(),
        project_id=project.id,
        version_number=1,
        label="v1.0-locked",
        is_locked=True,
        locked_at=now,
        snapshot_json={
            "requirements": [
                {
                    "id": "r1",
                    "code": "REQ-001",
                    "title": "SSO Login",
                    "category": "confirmed",
                    "priority": "must",
                    "feasibility_status": "existing_config",
                    "feasibility_notes": "Supported out of the box",
                }
            ],
            "estimate": {
                "hourly_rate": 175.0,
                "breakdown": [
                    {
                        "workstream": "Auth Setup",
                        "optimistic_hours": 4.0,
                        "likely_hours": 8.0,
                        "pessimistic_hours": 14.0,
                        "expected_hours": 8.33,
                        "hourly_rate": 175.0,
                    }
                ],
            },
        },
        proposal_markdown="# ERP Integration Proposal\n\nApproved scope.",
        created_at=now,
    )

    mock_session = AsyncMock()
    mock_session.add = MagicMock()
    mock_session.commit = AsyncMock()

    async def fake_refresh(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if getattr(obj, "created_at", None) is None:
            obj.created_at = now

    mock_session.refresh = AsyncMock(side_effect=fake_refresh)

    async def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_optional_user] = lambda: sample_user
    app.dependency_overrides[get_current_organization] = lambda: org
    try:
        with TestClient(app) as client:
            # 1. Draft version must be rejected
            mock_session.execute = AsyncMock(
                side_effect=[
                    SimpleNamespace(scalar_one_or_none=lambda: project),
                    SimpleNamespace(scalar_one_or_none=lambda: draft_version),
                ]
            )
            draft_resp = client.post(
                f"/api/v1/scope/projects/{project.id}/versions/{draft_version.id}/share",
                json={"expires_in_days": 30},
            )
            assert draft_resp.status_code == 422

            # 2. Locked version succeeds
            mock_session.execute = AsyncMock(
                side_effect=[
                    SimpleNamespace(scalar_one_or_none=lambda: project),
                    SimpleNamespace(scalar_one_or_none=lambda: locked_version),
                ]
            )
            ok_resp = client.post(
                f"/api/v1/scope/projects/{project.id}/versions/{locked_version.id}/share",
                json={"expires_in_days": 30},
            )
            assert ok_resp.status_code == 200
            share_data = ok_resp.json()
            token = share_data["share"]["token"]
            assert share_data["share_path"] == f"/share/{token}"

            # 3. Public read-only endpoint serves proposal and increments view_count
            share_link = ScopeShareLink(
                id=uuid.uuid4(),
                project_id=project.id,
                scope_version_id=locked_version.id,
                organization_id=org.id,
                token=token,
                expires_at=now + timedelta(days=30),
                is_revoked=False,
                view_count=0,
                created_at=now,
                updated_at=now,
            )
            mock_session.execute = AsyncMock(
                side_effect=[
                    SimpleNamespace(scalar_one_or_none=lambda: share_link),
                    SimpleNamespace(scalar_one_or_none=lambda: locked_version),
                    SimpleNamespace(scalar_one_or_none=lambda: project),
                ]
            )
            pub_resp = client.get(f"/api/v1/scope/shared/{token}")
            assert pub_resp.status_code == 200
            pub_json = pub_resp.json()
            assert pub_json["projectName"] == "ERP Integration"
            assert pub_json["versionLabel"] == "v1.0-locked"
            assert pub_json["viewCount"] == 1
            assert len(pub_json["requirements"]) == 1
            assert len(pub_json["estimateItems"]) == 1

            # 4. Revoked link returns 404
            share_link.is_revoked = True
            mock_session.execute = AsyncMock(
                return_value=SimpleNamespace(scalar_one_or_none=lambda: share_link)
            )
            revoked_resp = client.get(f"/api/v1/scope/shared/{token}")
            assert revoked_resp.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_gemini_embedder_produces_384_dim_normalized_vectors(monkeypatch) -> None:
    from app.services.knowledge.embedder import LocalEmbedder

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-gemini-key")
    embedder = LocalEmbedder(provider="gemini", model_name="gemini-embedding-001")

    fake_client = MagicMock()
    fake_client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[1.0] + [0.0] * 383)]
    )
    embedder._gemini_client = fake_client

    vecs = embedder.embed_texts(["Hello world"])
    assert len(vecs) == 1
    assert len(vecs[0]) == 384
    assert vecs[0][0] == pytest.approx(1.0)

    q_vec = embedder.embed_query("Search query")
    assert len(q_vec) == 384
