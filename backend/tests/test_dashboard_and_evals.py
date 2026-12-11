"""Tests for Phase 7/8/9/11 dashboard aggregation, evaluation suite/API, Docker, and workflow."""

import csv
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.v1 import dashboard, evaluations
from app.core.config import PROJECT_ROOT
from app.core.database import get_db
from app.core.errors import register_exception_handlers
from app.models.email import EmailRecord
from app.models.knowledge import IngestionJob
from app.models.scope import Meeting
from app.models.telemetry import EvaluationRun


def _create_test_app() -> FastAPI:
    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.include_router(dashboard.router, prefix="/api/v1")
    test_app.include_router(evaluations.router, prefix="/api/v1")
    return test_app


def _make_scalar_result(value):
    return SimpleNamespace(scalar_one_or_none=lambda: value)


def _make_rows_result(rows):
    return SimpleNamespace(all=lambda: rows)


def _make_scalars_result(items):
    return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: items))


def _make_one_result(row):
    return SimpleNamespace(one_or_none=lambda: row)


def test_dashboard_summary_empty_db_returns_zeros_without_fabrication() -> None:
    test_app = _create_test_app()

    # Sequence of 12 scalar counts + 3 telemetry queries + 4 recent activity queries + 1 usage aggregate
    responses = [
        *[_make_scalar_result(0) for _ in range(12)],
        _make_rows_result([]),
        _make_rows_result([]),
        _make_rows_result([]),
        _make_scalars_result([]),
        _make_scalars_result([]),
        _make_scalars_result([]),
        _make_scalars_result([]),
        _make_one_result((0, 0, 0, 0.0)),
    ]
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=responses)

    async def override_get_db():
        yield mock_db

    test_app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(test_app) as client:
            resp = client.get("/api/v1/dashboard/summary")
        assert resp.status_code == 200
        data = resp.json()

        for key in (
            "total_sources",
            "total_chunks",
            "ingestion_jobs",
            "successful_ingestions",
            "failed_ingestions",
            "knowledge_queries",
            "email_drafts",
            "email_approvals",
            "pending_email_reviews",
            "meetings_analyzed",
            "projects_count",
            "scope_changes",
        ):
            assert data[key] == 0

        assert data["telemetry_series"] == []
        assert data["recent_activity"] == []
        assert "gemini" in data["provider_health"]
        assert "groq" in data["provider_health"]
        assert data["provider_health"]["telemetry"] == {
            "total_calls": 0,
            "fallback_count": 0,
            "error_count": 0,
            "avg_latency_ms": 0.0,
        }
    finally:
        test_app.dependency_overrides.clear()


def test_dashboard_summary_populated_db_aggregates_real_rows() -> None:
    test_app = _create_test_app()
    now = datetime.now(timezone.utc)
    yesterday = now - timedelta(days=1)

    job = IngestionJob(
        id=uuid.uuid4(),
        source_id=uuid.uuid4(),
        job_type="url_crawl",
        status="completed",
        total_steps=3,
        completed_steps=3,
        created_at=now - timedelta(minutes=15),
    )
    email = EmailRecord(
        id=uuid.uuid4(),
        sender_email="client@acme.com",
        subject="SSO Setup Question",
        raw_body="How do we configure SAML?",
        status="drafted",
        created_at=now - timedelta(minutes=10),
        updated_at=now - timedelta(minutes=10),
    )
    meeting = Meeting(
        id=uuid.uuid4(),
        title="Discovery Kickoff",
        transcript_text="Confirmed: SAML SSO.",
        status="analyzed",
        created_at=now - timedelta(minutes=5),
        updated_at=now - timedelta(minutes=5),
    )
    eval_run = EvaluationRun(
        id=uuid.uuid4(),
        name="Offline Suite",
        dataset_name="all",
        total_cases=32,
        passed_cases=32,
        failed_cases=0,
        avg_faithfulness=1.0,
        avg_relevancy=0.98,
        avg_latency_ms=0.2,
        status="completed",
        results_json=[],
        created_at=now,
    )

    counts = [4, 128, 5, 4, 1, 22, 9, 6, 3, 2, 2, 3]
    responses = [
        *[_make_scalar_result(v) for v in counts],
        _make_rows_result([(date(2026, 12, 10), 10), (date(2026, 12, 11), 12)]),
        _make_rows_result([(date(2026, 12, 10), 4), (date(2026, 12, 11), 5)]),
        _make_rows_result([(date(2026, 12, 10), 410.5), (date(2026, 12, 11), 385.25)]),
        _make_scalars_result([job]),
        _make_scalars_result([email]),
        _make_scalars_result([meeting]),
        _make_scalars_result([eval_run]),
        _make_one_result((40, 2, 1, 397.5)),
    ]

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(side_effect=responses)

    async def override_get_db():
        yield mock_db

    test_app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(test_app) as client:
            resp = client.get("/api/v1/dashboard/summary")
        assert resp.status_code == 200
        data = resp.json()

        assert data["total_sources"] == 4
        assert data["total_chunks"] == 128
        assert data["ingestion_jobs"] == 5
        assert data["successful_ingestions"] == 4
        assert data["failed_ingestions"] == 1
        assert data["knowledge_queries"] == 22
        assert data["email_drafts"] == 9
        assert data["email_approvals"] == 6
        assert data["pending_email_reviews"] == 3
        assert data["meetings_analyzed"] == 2
        assert data["projects_count"] == 2
        assert data["scope_changes"] == 3

        assert len(data["telemetry_series"]) == 2
        assert data["telemetry_series"][0] == {
            "date": "2026-12-10",
            "rag_queries": 10,
            "emails_drafted": 4,
            "avg_latency_ms": 410.5,
        }
        assert len(data["recent_activity"]) == 4
        assert data["recent_activity"][0]["module"] == "Eval"
        assert data["provider_health"]["telemetry"] == {
            "total_calls": 40,
            "fallback_count": 2,
            "error_count": 1,
            "avg_latency_ms": 397.5,
        }
        assert yesterday < now
    finally:
        test_app.dependency_overrides.clear()


def test_dashboard_rejects_invalid_bearer_token() -> None:
    test_app = _create_test_app()
    mock_db = AsyncMock()

    async def override_get_db():
        yield mock_db

    test_app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(test_app) as client:
            resp = client.get(
                "/api/v1/dashboard/summary",
                headers={"Authorization": "Bearer not-a-valid-jwt"},
            )
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "authentication_error"
    finally:
        test_app.dependency_overrides.clear()


def test_evaluations_list_and_run_offline_persists_run() -> None:
    test_app = _create_test_app()
    existing_run = EvaluationRun(
        id=uuid.uuid4(),
        name="Baseline Run",
        dataset_name="all",
        total_cases=32,
        passed_cases=32,
        failed_cases=0,
        avg_faithfulness=1.0,
        avg_relevancy=0.98,
        avg_latency_ms=0.25,
        status="completed",
        results_json=[{"case_id": "KQA-001", "passed": True}],
        created_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
    )

    mock_db = AsyncMock()
    mock_db.add = MagicMock()
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()
    mock_db.execute = AsyncMock(return_value=_make_scalars_result([existing_run]))

    async def override_get_db():
        yield mock_db

    test_app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(test_app) as client:
            list_resp = client.get("/api/v1/evaluations")
            assert list_resp.status_code == 200
            listed = list_resp.json()
            assert len(listed) == 1
            assert listed[0]["name"] == "Baseline Run"

            run_resp = client.post(
                "/api/v1/evaluations/run",
                json={"name": "CI Offline Check", "dataset_name": "all", "mode": "offline"},
            )
            assert run_resp.status_code == 200
            created = run_resp.json()
            assert created["name"] == "CI Offline Check"
            assert created["dataset_name"] == "all"
            assert created["status"] == "completed"
            assert created["total_cases"] == 32
            assert created["passed_cases"] == 32
            assert created["failed_cases"] == 0
            assert created["avg_faithfulness"] >= 0.9
            assert created["avg_relevancy"] >= 0.9
            assert len(created["results_json"]) == 32
            mock_db.add.assert_called_once()
            mock_db.commit.assert_awaited_once()
            mock_db.refresh.assert_awaited_once()
    finally:
        test_app.dependency_overrides.clear()


def test_eval_datasets_schema_and_offline_runner(tmp_path: Path) -> None:
    datasets_dir = PROJECT_ROOT / "evals" / "datasets"
    expected_schemas = {
        "knowledge_qa.csv": {
            "case_id",
            "question",
            "source_title",
            "expected_keywords",
            "expected_citation_source",
            "expected_page",
            "should_abstain",
            "reference_context",
            "reference_answer",
        },
        "email_classification.csv": {
            "case_id",
            "sender_email",
            "subject",
            "body",
            "expected_category",
            "expected_urgency",
            "expected_risk",
            "expected_keywords",
        },
        "meeting_scope.csv": {
            "case_id",
            "meeting_title",
            "transcript_excerpt",
            "expected_confirmed",
            "expected_assumptions",
            "expected_missing_info",
            "expected_feasibility",
            "min_expected_hours",
            "max_expected_hours",
        },
    }

    for filename, required_cols in expected_schemas.items():
        path = datasets_dir / filename
        assert path.is_file(), f"Missing dataset {path}"
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            assert required_cols.issubset(set(reader.fieldnames or []))
            rows = list(reader)
            assert len(rows) >= 8

    with (datasets_dir / "knowledge_qa.csv").open("r", encoding="utf-8", newline="") as f:
        kqa_rows = list(csv.DictReader(f))
    assert any(r["should_abstain"].lower() == "true" for r in kqa_rows)
    assert any(r["should_abstain"].lower() == "false" for r in kqa_rows)

    with (datasets_dir / "email_classification.csv").open("r", encoding="utf-8", newline="") as f:
        email_cats = {r["expected_category"] for r in csv.DictReader(f)}
    assert email_cats == {
        "How-to",
        "Troubleshooting",
        "Project requests",
        "Refunds and cancellations",
        "Complaints",
        "Quote requests",
        "Follow-ups",
        "Other",
    }

    runner, _ = evaluations._load_eval_runner()
    exit_code = runner.main(["--mode", "offline", "--output-dir", str(tmp_path)])
    assert exit_code == 0

    json_file = tmp_path / "latest_eval.json"
    md_file = tmp_path / "latest_eval.md"
    assert json_file.is_file()
    assert md_file.is_file()

    report = json.loads(json_file.read_text(encoding="utf-8"))
    assert report["mode"] == "offline"
    assert report["total_cases"] == 32
    assert report["passed_cases"] == 32
    metrics = report["metrics"]
    for metric_key in (
        "retrieval_relevance",
        "citation_accuracy",
        "insufficient_evidence_abstention",
        "email_classification_accuracy",
        "requirement_extraction_completeness",
        "avg_latency_ms",
    ):
        assert metric_key in metrics
        assert metrics[metric_key] > 0

    md_text = md_file.read_text(encoding="utf-8")
    assert "Retrieval Relevance" in md_text
    assert "Citation Accuracy" in md_text
    assert "Insufficient-Evidence Abstention" in md_text
    assert "Email Classification Accuracy" in md_text
    assert "Requirement Extraction Completeness" in md_text


def test_docker_compose_frontend_dockerfile_and_github_workflow_validity() -> None:
    compose_path = PROJECT_ROOT / "docker-compose.yml"
    assert compose_path.is_file()
    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))

    services = compose["services"]
    assert {"db", "backend", "frontend"}.issubset(services.keys())

    db_svc = services["db"]
    assert db_svc["image"] == "pgvector/pgvector:pg16"
    assert any(str(v).startswith("pgdata:") for v in db_svc["volumes"])
    assert "healthcheck" in db_svc

    backend_svc = services["backend"]
    assert backend_svc["build"]["context"] == "./backend"
    assert "alembic upgrade head" in backend_svc["command"]
    assert "uvicorn app.main:app" in backend_svc["command"]
    assert any(str(v).startswith("hf_cache:") for v in backend_svc["volumes"])
    assert backend_svc["depends_on"]["db"]["condition"] == "service_healthy"

    frontend_svc = services["frontend"]
    assert frontend_svc["build"]["context"] == "./frontend"
    assert "NEXT_PUBLIC_API_BASE_URL" in frontend_svc["environment"]
    assert "NEXT_PUBLIC_API_BASE_URL" in frontend_svc["build"]["args"]
    assert frontend_svc["depends_on"]["backend"]["condition"] == "service_healthy"

    assert "pgdata" in compose["volumes"]
    assert "hf_cache" in compose["volumes"]

    fe_dockerfile = (PROJECT_ROOT / "frontend" / "Dockerfile").read_text(encoding="utf-8")
    assert "NEXT_PUBLIC_API_BASE_URL" in fe_dockerfile
    assert "npm run build" in fe_dockerfile
    assert "EXPOSE 3000" in fe_dockerfile
    assert "next" in fe_dockerfile and "start" in fe_dockerfile

    workflow_path = PROJECT_ROOT / ".github" / "workflows" / "scheduled-crawl.yml"
    assert workflow_path.is_file()
    workflow_text = workflow_path.read_text(encoding="utf-8")
    workflow = yaml.safe_load(workflow_text)

    triggers = workflow.get("on") if "on" in workflow else workflow.get(True)
    assert triggers is not None
    assert "schedule" in triggers
    assert "workflow_dispatch" in triggers
    assert "cron" in triggers["schedule"][0]

    assert "secrets.CRAWL_API_TOKEN" in workflow_text
    assert "/knowledge/ingestion/run" in workflow_text
    assert "MAX_ATTEMPTS" in workflow_text
    assert "set -x" not in workflow_text
    assert "curl -v" not in workflow_text
