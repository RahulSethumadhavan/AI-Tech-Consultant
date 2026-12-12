"""Comprehensive tests for Phase 5 (Email Assistant) and Phase 6 (Meeting-to-Scope Agent)."""

import io
import uuid
from collections import Counter
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from docx import Document as DocxDocument
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pypdf import PdfReader
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas

from app.api.v1 import emails as emails_router
from app.api.v1 import scope as scope_router
from app.core.database import get_db
from app.core.errors import AuthorizationError, ValidationError, register_exception_handlers
from app.models.conversation import Escalation
from app.models.email import (
    EmailApproval,
    EmailClassification,
    EmailDraft,
    EmailFeedback,
    EmailRecord,
)
from app.models.scope import (
    Estimate,
    Meeting,
    Project,
    Requirement,
    ScopeChange,
    ScopeVersion,
)
from app.services.ai.gemini_client import GeminiClient
from app.services.ai.groq_client import GroqClient
from app.services.ai.provider_router import AIProviderRouter
from app.services.email.assistant import (
    EMAIL_CATEGORIES,
    EmailAssistantService,
    EmailClassificationOutput,
    EmailDraftOutput,
    normalize_category,
    validate_email_draft,
)
from app.services.email.parser import parse_email_bytes, parse_manual_email
from app.services.scope.agent import (
    FeasibilityAssessmentItem,
    FeasibilityBatchOutput,
    MeetingAnalysisOutput,
    ExtractedRequirementItem,
    PERTScopeEstimateOutput,
    EstimateWorkstreamItem,
    ProposalMarkdownOutput,
    ScopeAgentService,
    ScopeComparisonOutput,
    ScopeDiffEntry,
    compute_pert_hours,
    parse_transcript_bytes,
)
from app.services.scope.exporter import export_scope_to_docx, export_scope_to_pdf


# ---------------------------------------------------------------------------
# In-memory AsyncSession stub for end-to-end service & FastAPI router tests
# ---------------------------------------------------------------------------


class _FakeResult:
    def __init__(self, rows: list[Any], *, scalar_val: Any = None) -> None:
        self._rows = rows
        self._scalar_val = scalar_val

    def scalar(self) -> Any:
        if self._scalar_val is not None:
            return self._scalar_val
        return self._rows[0] if self._rows else None

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalars(self) -> "_FakeResult":
        return self

    def all(self) -> list[Any]:
        return list(self._rows)


class InMemoryAsyncDB:
    """Minimal in-memory SQLAlchemy-compatible AsyncSession for unit & router tests."""

    def __init__(self) -> None:
        self.store: dict[type, list[Any]] = {
            EmailRecord: [],
            EmailClassification: [],
            EmailDraft: [],
            EmailApproval: [],
            EmailFeedback: [],
            Escalation: [],
            Project: [],
            Meeting: [],
            Requirement: [],
            Estimate: [],
            ScopeVersion: [],
            ScopeChange: [],
        }

    def add(self, obj: Any) -> None:
        now = datetime.now(timezone.utc)
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if hasattr(obj, "created_at") and getattr(obj, "created_at", None) is None:
            obj.created_at = now
        if hasattr(obj, "updated_at") and getattr(obj, "updated_at", None) is None:
            obj.updated_at = now
        cls = type(obj)
        if cls in self.store and obj not in self.store[cls]:
            self.store[cls].append(obj)

    async def flush(self) -> None:
        self._sync_relationships()

    async def commit(self) -> None:
        self._sync_relationships()

    async def refresh(self, _obj: Any) -> None:
        self._sync_relationships()

    def _sync_relationships(self) -> None:
        for rec in self.store[EmailRecord]:
            rec.classifications = [
                c for c in self.store[EmailClassification] if c.email_id == rec.id
            ]
            rec.drafts = sorted(
                [d for d in self.store[EmailDraft] if d.email_id == rec.id],
                key=lambda d: d.version,
            )
            rec.approvals = [a for a in self.store[EmailApproval] if a.email_id == rec.id]
            rec.feedback_entries = [
                f for f in self.store[EmailFeedback] if f.email_id == rec.id
            ]

        for proj in self.store[Project]:
            proj.meetings = [m for m in self.store[Meeting] if m.project_id == proj.id]
            proj.requirements = [r for r in self.store[Requirement] if r.project_id == proj.id]
            proj.estimates = [e for e in self.store[Estimate] if e.project_id == proj.id]
            proj.scope_versions = sorted(
                [v for v in self.store[ScopeVersion] if v.project_id == proj.id],
                key=lambda v: v.version_number,
            )

    @staticmethod
    def _extract_uuids(stmt: Any) -> list[uuid.UUID]:
        compiled = stmt.compile()
        found: list[uuid.UUID] = []
        for val in compiled.params.values():
            if isinstance(val, uuid.UUID):
                found.append(val)
            elif isinstance(val, str):
                try:
                    found.append(uuid.UUID(val))
                except ValueError:
                    pass
        return found

    @staticmethod
    def _extract_param_strings(stmt: Any) -> list[str]:
        compiled = stmt.compile()
        return [str(v) for v in compiled.params.values() if isinstance(v, str)]

    async def execute(self, stmt: Any) -> _FakeResult:
        self._sync_relationships()
        sql = str(stmt)
        uuids = self._extract_uuids(stmt)
        strs = self._extract_param_strings(stmt)

        # Stats queries for Email Assistant
        if "count(" in sql.lower() and "email_records" in sql and "GROUP BY" not in sql:
            return _FakeResult([], scalar_val=len(self.store[EmailRecord]))

        if "GROUP BY email_records.status" in sql:
            counts = Counter(r.status for r in self.store[EmailRecord])
            return _FakeResult(list(counts.items()))

        if "GROUP BY email_classifications.category" in sql:
            counts = Counter(c.category for c in self.store[EmailClassification])
            return _FakeResult(list(counts.items()))

        if "email_approvals.decision" in sql and "email_classifications.category" in sql:
            target_cat = strs[0] if strs else ""
            cat_email_ids = {
                c.email_id
                for c in self.store[EmailClassification]
                if c.category == target_cat
            }
            matching = [
                a for a in self.store[EmailApproval] if a.email_id in cat_email_ids
            ]
            matching.sort(key=lambda a: a.created_at, reverse=True)
            return _FakeResult([(a.decision, target_cat) for a in matching])

        if "FROM email_records" in sql:
            rows = list(self.store[EmailRecord])
            if uuids:
                rows = [
                    r
                    for r in rows
                    if r.id in uuids or getattr(r, "organization_id", None) in uuids
                ]
            if "email_records.status =" in sql and strs:
                rows = [r for r in rows if r.status == strs[0]]
            rows.sort(key=lambda r: r.created_at, reverse=True)
            return _FakeResult(rows)

        if "FROM email_classifications" in sql:
            rows = list(self.store[EmailClassification])
            if uuids:
                rows = [c for c in rows if c.email_id in uuids]
            rows.sort(key=lambda c: c.created_at, reverse=True)
            return _FakeResult(rows)

        if "FROM email_drafts" in sql:
            rows = list(self.store[EmailDraft])
            if len(uuids) == 2:
                rows = [d for d in rows if d.id == uuids[0] and d.email_id == uuids[1]]
            elif len(uuids) == 1:
                rows = [d for d in rows if d.email_id == uuids[0] or d.id == uuids[0]]
            rows.sort(key=lambda d: d.version, reverse=True)
            return _FakeResult(rows)

        if "FROM projects" in sql:
            rows = list(self.store[Project])
            if uuids:
                rows = [
                    p
                    for p in rows
                    if p.id in uuids or getattr(p, "organization_id", None) in uuids
                ]
            rows.sort(key=lambda p: p.updated_at, reverse=True)
            return _FakeResult(rows)

        if "FROM scope_versions" in sql:
            rows = list(self.store[ScopeVersion])
            if len(uuids) == 2:
                rows = [v for v in rows if v.id == uuids[0] and v.project_id == uuids[1]]
            elif len(uuids) == 1:
                rows = [v for v in rows if v.project_id == uuids[0] or v.id == uuids[0]]
            rows.sort(key=lambda v: v.version_number, reverse=True)
            return _FakeResult(rows)

        if "FROM scope_changes" in sql:
            rows = list(self.store[ScopeChange])
            if uuids:
                rows = [c for c in rows if c.project_id in uuids]
            rows.sort(key=lambda c: c.created_at, reverse=True)
            return _FakeResult(rows)

        return _FakeResult([])


# ---------------------------------------------------------------------------
# Mock AI Router & KB Retriever factories
# ---------------------------------------------------------------------------


def _build_mock_ai_router(
    *,
    email_category: str = "Quote requests",
    draft_body: str = "Hello Jane,\n\nPer our Architecture Spec [1], enterprise SSO and HNSW retrieval are included in Tier 1.\n\nBest,\nConsultant",
    feasibility_override: str = "existing_config",
) -> AIProviderRouter:
    async def groq_create(**kwargs):
        messages = kwargs.get("messages", [])
        combined = "\n".join(m.get("content", "") for m in messages)
        if "Classify" in combined or "triage classifier" in combined:
            content = EmailClassificationOutput(
                category=email_category,
                intent="request_pricing_and_architecture",
                urgency="high",
                sentiment="neutral",
                risk_level="low",
                confidence=0.94,
                rationale="Client asks for enterprise tier pricing and architecture specs.",
            ).model_dump_json()
        else:
            content = EmailDraftOutput(
                subject="Re: Enterprise RAG Pricing & SLA",
                body=draft_body,
                cited_numbers=[1],
            ).model_dump_json()
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
            usage=SimpleNamespace(prompt_tokens=50, completion_tokens=30, total_tokens=80),
        )

    async def gemini_generate(*, model, contents, config=None):
        prompt_text = str(contents)
        sys_text = str(getattr(config, "system_instruction", "") or "")
        if "ScopeComparisonOutput" in sys_text:
            payload = ScopeComparisonOutput(
                changes=[
                    ScopeDiffEntry(
                        change_type="added",
                        code="REQ-005",
                        title="Slack Escalation Webhook",
                        summary="Client requested real-time Slack webhook alerts for P1 escalations.",
                        previous_value=None,
                        current_value="Send Slack alert on P1 escalation",
                    ),
                    ScopeDiffEntry(
                        change_type="modified",
                        code="REQ-001",
                        title="SSO & RBAC Authentication",
                        summary="Expanded from SAML only to SAML + OIDC.",
                        previous_value="SAML SSO",
                        current_value="SAML + OIDC SSO",
                    ),
                    ScopeDiffEntry(
                        change_type="out_of_scope",
                        code="REQ-003",
                        title="Mobile Native App",
                        summary="Deferred to Phase 2 per follow-up decision.",
                        previous_value="Included in v1",
                        current_value="Out of scope for v1",
                    ),
                    ScopeDiffEntry(
                        change_type="removed",
                        code="REQ-004",
                        title="Data Retention Policy",
                        summary="Handled by existing enterprise compliance team; removed from project scope.",
                        previous_value="Included in discovery",
                        current_value=None,
                    ),
                ],
                timeline_delta="+1 week for Slack webhook integration",
            ).model_dump_json()
        elif "FeasibilityBatchOutput" in sys_text:
            payload = FeasibilityBatchOutput(
                assessments=[
                    FeasibilityAssessmentItem(
                        code="REQ-001",
                        feasibility_status=feasibility_override,
                        feasibility_notes="Supported via standard identity provider configuration [1].",
                    ),
                    FeasibilityAssessmentItem(
                        code="REQ-002",
                        feasibility_status="existing_with_limitations",
                        feasibility_notes="Supported up to 25MB uploads per file [1].",
                    ),
                    FeasibilityAssessmentItem(
                        code="REQ-003",
                        feasibility_status="custom_development",
                        feasibility_notes="Requires bespoke mobile client.",
                    ),
                    FeasibilityAssessmentItem(
                        code="REQ-004",
                        feasibility_status="requires_clarification",
                        feasibility_notes="Retention window still TBD by client legal.",
                    ),
                    FeasibilityAssessmentItem(
                        code="REQ-005",
                        feasibility_status="custom_development",
                        feasibility_notes="Requires custom webhook dispatcher.",
                    ),
                ]
            ).model_dump_json()
        elif "PERTScopeEstimateOutput" in sys_text:
            payload = PERTScopeEstimateOutput(
                title="Discovery & Platform Rollout Estimate",
                breakdown=[
                    EstimateWorkstreamItem(
                        workstream="Identity & Security Setup",
                        optimistic_hours=8.0,
                        likely_hours=12.0,
                        pessimistic_hours=22.0,
                        rationale="SAML/OIDC configuration and RBAC testing",
                    ),
                    EstimateWorkstreamItem(
                        workstream="Knowledge Brain & Integrations",
                        optimistic_hours=16.0,
                        likely_hours=24.0,
                        pessimistic_hours=38.0,
                        rationale="Ingestion pipeline and custom connectors",
                    ),
                ],
                assumptions=["Client provides sandbox IdP metadata within 3 business days."],
                confidence=0.82,
            ).model_dump_json()
        elif "ProposalMarkdownOutput" in sys_text:
            payload = ProposalMarkdownOutput(
                proposal_markdown=(
                    "# Scope Proposal\n\n"
                    "## Confirmed Requirements\n- REQ-001: SSO & RBAC Authentication\n\n"
                    "## AI-Assisted 3-Point PERT Estimate\n- Expected effort calculated via PERT."
                )
            ).model_dump_json()
        else:
            # Initial or follow-up transcript extraction
            is_followup = "follow-up" in prompt_text.lower() or "slack" in prompt_text.lower()
            reqs = [
                ExtractedRequirementItem(
                    code="REQ-001",
                    title="SSO & RBAC Authentication",
                    description="SAML + OIDC SSO" if is_followup else "SAML SSO",
                    category="confirmed",
                    priority="must",
                    owner="Security Lead",
                ),
                ExtractedRequirementItem(
                    code="REQ-002",
                    title="Document Ingestion Pipeline",
                    description="Ingest PDF and DOCX knowledge sources with 25MB limit.",
                    category="ai_interpretation",
                    priority="must",
                ),
                ExtractedRequirementItem(
                    code="REQ-003",
                    title="Mobile Native App",
                    description="Optional mobile client",
                    category="assumption",
                    priority="could",
                ),
                ExtractedRequirementItem(
                    code="REQ-004",
                    title="Data Retention Policy",
                    description="Legal retention window to be confirmed by client.",
                    category="missing_info",
                    priority="should",
                ),
            ]
            if is_followup:
                reqs.append(
                    ExtractedRequirementItem(
                        code="REQ-005",
                        title="Slack Escalation Webhook",
                        description="Send Slack alert on P1 escalation",
                        category="confirmed",
                        priority="must",
                    )
                )
            payload = MeetingAnalysisOutput(
                summary="Aligned on enterprise RAG deployment, SSO, and ingestion scope.",
                participants=["Alice (Client VP)", "Elena (Consultant)"],
                timeline="6 weeks total (2 weeks discovery/setup, 4 weeks build & UAT)",
                requirements=reqs,
                open_questions=["What is the exact GDPR audit log retention period?"],
                dependencies=["Client Okta sandbox access"],
                constraints=["No external auto-send of client emails"],
                risks=["Delayed IdP metadata could push UAT by 1 week"],
                acceptance_criteria=["100% citation verification on golden eval set"],
            ).model_dump_json()

        return SimpleNamespace(
            text=payload,
            usage_metadata=SimpleNamespace(
                prompt_token_count=100, candidates_token_count=60, total_token_count=160
            ),
        )

    groq_sdk = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock(side_effect=groq_create)))
    )
    gemini_sdk = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=AsyncMock(side_effect=gemini_generate)))
    )
    return AIProviderRouter(
        gemini_client=GeminiClient(api_key="test-gem", sdk_client=gemini_sdk),
        groq_client=GroqClient(api_key="test-groq", sdk_client=groq_sdk),
        persist_logs=False,
    )


async def _sample_retriever(**_kwargs) -> list[SimpleNamespace]:
    return [
        SimpleNamespace(
            chunk_id=uuid.uuid4(),
            source_id=uuid.uuid4(),
            source_title="Enterprise Architecture Spec.pdf",
            page_id=uuid.uuid4(),
            page_number=4,
            quoted_text="Enterprise Tier 1 supports SAML SSO, 25MB uploads, and 384-dim pgvector HNSW.",
            score=0.91,
        )
    ]


async def _empty_retriever(**_kwargs) -> list[Any]:
    return []


# ---------------------------------------------------------------------------
# Phase 5: Email Parser, Classifier, Validator, Approval Streak & Router Tests
# ---------------------------------------------------------------------------


def test_parse_eml_and_txt_and_reject_invalid() -> None:
    eml_bytes = (
        b'From: "Jane Doe" <jane@acme.com>\r\n'
        b"To: support@aitech.dev\r\n"
        b"Subject: Quote request for RAG rollout\r\n"
        b"Message-ID: <msg-42@acme.com>\r\n"
        b"Date: Tue, 10 Dec 2026 10:15:00 +0000\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Hi team,\r\nPlease share pricing for Enterprise Tier 1.\r\n"
    )
    parsed = parse_email_bytes(eml_bytes, filename="inquiry.eml")
    assert parsed.sender_name == "Jane Doe"
    assert parsed.sender_email == "jane@acme.com"
    assert parsed.recipient_email == "support@aitech.dev"
    assert parsed.subject == "Quote request for RAG rollout"
    assert parsed.external_message_id == "<msg-42@acme.com>"
    assert "Enterprise Tier 1" in parsed.raw_body

    txt_bytes = (
        b"From: Bob Smith <bob@contoso.io>\n"
        b"Subject: API integration question\n\n"
        b"How do we configure OIDC?"
    )
    parsed_txt = parse_email_bytes(txt_bytes, filename="note.txt")
    assert parsed_txt.sender_email == "bob@contoso.io"
    assert parsed_txt.subject == "API integration question"

    with pytest.raises(ValidationError):
        parse_email_bytes(b"binary", filename="malware.exe")


def test_email_categories_and_draft_validation() -> None:
    assert len(EMAIL_CATEGORIES) == 8
    assert normalize_category("refunds and cancellations") == "Refunds and cancellations"
    assert normalize_category("unknown-bucket") == "Other"

    citations = [{"citation_number": 1, "source_title": "Spec.pdf", "quoted_text": "SLA is 99.9%."}]

    valid = validate_email_draft(
        "Per our Spec [1], uptime SLA is 99.9%. A consultant will follow up shortly.",
        citations,
        category="How-to",
        risk_level="low",
    )
    assert valid.is_valid is True
    assert valid.requires_human_review is True
    assert valid.unsupported_claims == []
    assert valid.unauthorized_promises == []

    bad = validate_email_draft(
        "We will refund your payment immediately with 100% uptime [9] and approved a 25% discount.",
        citations,
        category="Refunds and cancellations",
        risk_level="high",
    )
    assert bad.is_valid is False
    assert any("[9]" in msg for msg in bad.unsupported_claims)
    assert len(bad.unauthorized_promises) >= 2


async def test_email_consecutive_approval_tracking_and_escalation() -> None:
    db = InMemoryAsyncDB()
    router = _build_mock_ai_router(email_category="Quote requests")
    service = EmailAssistantService(ai_router=router, retriever=_sample_retriever)

    # Approve 5 consecutive drafts in "Quote requests" -> reaches threshold=5, NEVER auto-sends
    last_approval_res = None
    for idx in range(5):
        parsed = parse_manual_email(
            {
                "sender_email": f"client{idx}@acme.com",
                "sender_name": f"Client {idx}",
                "subject": f"Pricing request #{idx}",
                "raw_body": "Can you share Enterprise Tier 1 pricing?",
            }
        )
        analyzed = await service.analyze_email(db, parsed)
        assert analyzed["auto_send_executed"] is False
        assert analyzed["classification"].category == "Quote requests"
        last_approval_res = await service.approve_draft(db, analyzed["email"].id)
        assert last_approval_res["auto_send_executed"] is False
        assert last_approval_res["consecutive_approval_count"] == idx + 1

    assert last_approval_res is not None
    assert last_approval_res["threshold_reached"] is True

    # Rejecting resets consecutive approval streak for that category
    parsed_6 = parse_manual_email(
        {
            "sender_email": "client6@acme.com",
            "subject": "Pricing request #6",
            "raw_body": "Need custom quote.",
        }
    )
    analyzed_6 = await service.analyze_email(db, parsed_6)
    rejected = await service.reject_draft(db, analyzed_6["email"].id, notes="Missing scope")
    assert rejected["consecutive_approval_count"] == 0

    # Escalation creates Escalation record
    esc_res = await service.escalate_email(
        db, analyzed_6["email"].id, reason="Requires VP pricing sign-off", severity="high"
    )
    assert esc_res["escalation"].source_entity_type == "email"
    assert esc_res["escalation"].status == "open"
    assert esc_res["email"].status == "escalated"


def test_emails_api_routes_end_to_end() -> None:
    db = InMemoryAsyncDB()
    router = _build_mock_ai_router(email_category="Troubleshooting")
    service = EmailAssistantService(ai_router=router, retriever=_sample_retriever)

    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.include_router(emails_router.router, prefix="/api/v1")

    async def override_db():
        yield db

    test_app.dependency_overrides[get_db] = override_db
    test_app.dependency_overrides[emails_router._get_email_service] = lambda: service

    with TestClient(test_app) as client:
        # 1. Analyze JSON payload
        resp = client.post(
            "/api/v1/emails/analyze",
            json={
                "sender_email": "ops@retail.com",
                "sender_name": "Hannah",
                "subject": "Latency during bulk ingestion",
                "raw_body": "We observed slower HNSW queries during bulk upload.",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        email_id = data["email"]["id"]
        assert data["classification"]["category"] == "Troubleshooting"
        assert data["auto_send_executed"] is False

        # 2. Analyze multipart .eml upload
        eml_bytes = (
            b"From: Alex <alex@bank.com>\r\n"
            b"Subject: SSO configuration\r\n\r\n"
            b"How do we configure SAML?"
        )
        eml_resp = client.post(
            "/api/v1/emails/analyze",
            files={"file": ("sso.eml", eml_bytes, "message/rfc822")},
        )
        assert eml_resp.status_code == 200

        # 3. List + Stats + Detail
        list_resp = client.get("/api/v1/emails")
        assert list_resp.status_code == 200
        assert len(list_resp.json()["items"]) == 2

        stats_resp = client.get("/api/v1/emails/stats")
        assert stats_resp.status_code == 200
        assert stats_resp.json()["total_processed"] == 2

        detail_resp = client.get(f"/api/v1/emails/{email_id}")
        assert detail_resp.status_code == 200
        assert len(detail_resp.json()["drafts"]) == 1

        # 4. Edit, Regenerate, Approve, Feedback, Escalate
        edit_resp = client.put(
            f"/api/v1/emails/{email_id}/draft",
            json={"body": "Updated reply grounded in [1]."},
        )
        assert edit_resp.status_code == 200
        assert edit_resp.json()["draft"]["draft_status"] == "human_edited"

        regen_resp = client.post(
            f"/api/v1/emails/{email_id}/regenerate",
            json={"instructions": "Keep it concise."},
        )
        assert regen_resp.status_code == 200
        assert regen_resp.json()["draft"]["version"] == 2

        approve_resp = client.post(
            f"/api/v1/emails/{email_id}/approve",
            json={"notes": "Looks good"},
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["consecutive_approval_count"] == 1
        assert approve_resp.json()["auto_send_executed"] is False

        fb_resp = client.post(
            f"/api/v1/emails/{email_id}/feedback",
            json={"rating": 5, "comment": "Accurate citation."},
        )
        assert fb_resp.status_code == 200

        esc_resp = client.post(
            f"/api/v1/emails/{email_id}/escalate",
            json={"reason": "Customer requested live call", "severity": "medium"},
        )
        assert esc_resp.status_code == 200
        assert esc_resp.json()["escalation"]["status"] == "open"


# ---------------------------------------------------------------------------
# Phase 6: Scope Agent, Feasibility Guardrail, PERT, Baseline Lock, Diff & Export
# ---------------------------------------------------------------------------


def test_transcript_parsing_docx_and_pdf_and_pert() -> None:
    # Build DOCX in memory
    doc = DocxDocument()
    doc.add_paragraph("Alice: We confirm SAML SSO is mandatory.")
    doc.add_paragraph("Bob: Legal retention window is still TBD.")
    docx_buf = io.BytesIO()
    doc.save(docx_buf)
    parsed_docx = parse_transcript_bytes(docx_buf.getvalue(), filename="discovery.docx")
    assert "SAML SSO is mandatory" in parsed_docx

    # Build PDF in memory
    pdf_buf = io.BytesIO()
    c = canvas.Canvas(pdf_buf, pagesize=LETTER)
    c.drawString(72, 720, "Alice: Discovery meeting transcript line one.")
    c.save()
    parsed_pdf = parse_transcript_bytes(pdf_buf.getvalue(), filename="discovery.pdf")
    assert "Discovery meeting transcript" in parsed_pdf

    # PERT formula (O + 4M + P) / 6
    assert compute_pert_hours(6, 12, 24) == 13.0


async def test_scope_missing_kb_evidence_never_marks_unsupported() -> None:
    db = InMemoryAsyncDB()
    # Even when AI tries to say "custom_development", empty KB evidence must coerce to requires_clarification
    router = _build_mock_ai_router(feasibility_override="custom_development")
    service = ScopeAgentService(ai_router=router, retriever=_empty_retriever)

    result = await service.ingest_meeting_and_scope(
        db,
        title="Initial Discovery",
        project_name="Acme RAG",
        client_name="Acme Corp",
        transcript_text="Alice: We need SAML SSO and audit retention.",
        hourly_rate=150.0,
    )

    for req in result["requirements"]:
        assert req.feasibility_status == "requires_clarification"
        assert req.feasibility_notes
    req_001 = next(r for r in result["requirements"] if r.code == "REQ-001")
    assert "requires_clarification" in (req_001.feasibility_notes or "")


async def test_scope_lifecycle_lock_compare_and_docx_pdf_export() -> None:
    db = InMemoryAsyncDB()
    router = _build_mock_ai_router()
    service = ScopeAgentService(ai_router=router, retriever=_sample_retriever)

    initial = await service.ingest_meeting_and_scope(
        db,
        title="Kickoff Discovery",
        project_name="Global FinOps AI",
        client_name="FinOps Inc",
        transcript_text="Alice: SAML SSO is confirmed. Mobile app might be nice.",
        hourly_rate=200.0,
    )
    project = initial["project"]
    v1 = initial["scope_version"]
    assert v1.version_number == 1
    assert v1.is_locked is False

    # Verify all 4 requirement categories are preserved
    cats = {r.category for r in initial["requirements"]}
    assert {"confirmed", "ai_interpretation", "assumption", "missing_info"}.issubset(cats)

    # Verify PERT estimate
    est = initial["estimate"]
    assert est.created_by_ai is True
    assert est.expected_hours == compute_pert_hours(
        est.optimistic_hours, est.likely_hours, est.pessimistic_hours
    )
    assert est.total_cost_estimate == round(est.expected_hours * 200.0, 2)

    # Lock baseline v1
    locked = await service.approve_scope_version(db, project.id, v1.id)
    assert locked["scope_version"].is_locked is True
    assert locked["project"].status == "baseline_locked"

    # Attempt to overwrite locked baseline without authorization -> must fail
    with pytest.raises(AuthorizationError):
        await service.approve_scope_version(db, project.id, v1.id)

    # Follow-up comparison creates v2 without mutating locked v1
    cmp_res = await service.compare_followup_transcript(
        db,
        project.id,
        title="Follow-up Scope Alignment",
        transcript_text="Alice: Let's add Slack escalation webhook, expand SSO to OIDC, and move Mobile App out of scope.",
        hourly_rate=200.0,
    )
    v2 = cmp_res["scope_version"]
    assert v2.version_number == 2
    assert v2.is_locked is False
    assert v1.is_locked is True  # locked baseline untouched

    change_types = {c.change_type for c in cmp_res["changes"]}
    assert {"added", "modified", "removed", "out_of_scope"}.issubset(change_types)

    # Export DOCX and PDF bytes
    docx_bytes = export_scope_to_docx(v2, project=project)
    assert docx_bytes[:2] == b"PK"
    parsed_back_doc = DocxDocument(io.BytesIO(docx_bytes))
    assert any("Global FinOps AI" in p.text for p in parsed_back_doc.paragraphs)

    pdf_bytes = export_scope_to_pdf(v2, project=project)
    assert pdf_bytes.startswith(b"%PDF-")
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) >= 1


def test_scope_api_routes_end_to_end() -> None:
    db = InMemoryAsyncDB()
    router = _build_mock_ai_router()
    service = ScopeAgentService(ai_router=router, retriever=_sample_retriever)

    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.include_router(scope_router.router, prefix="/api/v1")

    async def override_db():
        yield db

    test_app.dependency_overrides[get_db] = override_db
    test_app.dependency_overrides[scope_router._get_scope_service] = lambda: service

    with TestClient(test_app) as client:
        # Empty workspace check
        empty_current = client.get("/api/v1/scope/current")
        assert empty_current.status_code == 200
        assert empty_current.json()["requirements"] == []

        # Create via JSON
        ingest_resp = client.post(
            "/api/v1/scope/meetings",
            json={
                "title": "Discovery Call 1",
                "project_name": "Enterprise Knowledge Hub",
                "client_name": "Apex Retail",
                "transcript_text": "Alice: SAML SSO is confirmed for Q1.",
                "hourly_rate": 175.0,
            },
        )
        assert ingest_resp.status_code == 200
        body = ingest_resp.json()
        project_id = body["project"]["id"]
        v1_id = body["scope_version"]["id"]

        # List, detail, current
        assert len(client.get("/api/v1/scope/projects").json()["items"]) == 1
        assert client.get(f"/api/v1/scope/projects/{project_id}").status_code == 200
        curr = client.get("/api/v1/scope/current").json()
        assert curr["projectId"] == project_id
        assert len(curr["requirements"]) >= 4

        # Lock baseline & verify second lock without auth returns 403
        lock_resp = client.post(
            f"/api/v1/scope/projects/{project_id}/versions/{v1_id}/approve"
        )
        assert lock_resp.status_code == 200
        assert lock_resp.json()["scope_version"]["is_locked"] is True

        relock_resp = client.post(
            f"/api/v1/scope/projects/{project_id}/versions/{v1_id}/approve"
        )
        assert relock_resp.status_code == 403

        # Explicit authorization allows updating lock metadata
        auth_relock = client.post(
            f"/api/v1/scope/projects/{project_id}/versions/{v1_id}/approve",
            json={
                "allow_overwrite": True,
                "authorization_reason": "Signed change order #CO-12",
            },
        )
        assert auth_relock.status_code == 200

        # Compare follow-up transcript via multipart .docx upload
        followup_doc = DocxDocument()
        followup_doc.add_paragraph(
            "Alice: Add Slack escalation webhook and move Mobile App out of scope."
        )
        followup_buf = io.BytesIO()
        followup_doc.save(followup_buf)
        cmp_resp = client.post(
            f"/api/v1/scope/projects/{project_id}/compare",
            files={
                "file": (
                    "followup.docx",
                    followup_buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            data={"title": "Follow-up Call"},
        )
        assert cmp_resp.status_code == 200
        v2_id = cmp_resp.json()["scope_version"]["id"]
        assert len(cmp_resp.json()["changes"]) >= 3

        # Export DOCX & PDF
        docx_resp = client.get(
            f"/api/v1/scope/projects/{project_id}/versions/{v2_id}/export?format=docx"
        )
        assert docx_resp.status_code == 200
        assert docx_resp.content[:2] == b"PK"

        pdf_resp = client.get(
            f"/api/v1/scope/projects/{project_id}/versions/{v2_id}/export?format=pdf"
        )
        assert pdf_resp.status_code == 200
        assert pdf_resp.content.startswith(b"%PDF-")
