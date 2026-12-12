"""Evaluations router for listing persisted runs and executing CSV evaluation suites."""

import asyncio
import importlib.util
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from typing import Any, Literal, Optional

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import BACKEND_ROOT, PROJECT_ROOT, settings
from app.core.database import get_db
from app.core.errors import NotFoundError, ValidationError
from app.core.security import get_optional_user
from app.models.telemetry import EvaluationRun
from app.models.user import User
from app.schemas.workflows import EvaluationRunRead

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


class EvaluationRunRequest(BaseModel):
    name: Optional[str] = Field(default=None, max_length=255)
    dataset_name: Literal[
        "all",
        "knowledge_qa",
        "brilliant_directories_qa",
        "email_classification",
        "meeting_scope",
    ] = "all"
    mode: Literal["offline", "live"] = "offline"
    api_base_url: Optional[str] = None


def _resolve_evals_dir() -> Path:
    candidates = [
        PROJECT_ROOT / "evals",
        BACKEND_ROOT / "evals",
        Path("/evals"),
    ]
    for candidate in candidates:
        if (candidate / "run_evals.py").is_file() and (candidate / "datasets").is_dir():
            return candidate
    raise NotFoundError(
        "Evaluation suite directory (evals/datasets) not found",
        details={"searched_paths": [str(c) for c in candidates]},
    )


def _load_eval_runner() -> tuple[ModuleType, Path]:
    evals_dir = _resolve_evals_dir()
    runner_path = evals_dir / "run_evals.py"
    module_name = "evals.run_evals"
    if module_name in sys.modules:
        return sys.modules[module_name], evals_dir

    spec = importlib.util.spec_from_file_location(module_name, runner_path)
    if spec is None or spec.loader is None:
        raise ValidationError(f"Unable to load evaluation runner at {runner_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module, evals_dir


@router.get("", response_model=list[EvaluationRunRead])
@router.get("/", response_model=list[EvaluationRunRead], include_in_schema=False)
async def list_evaluation_runs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _user: Optional[User] = Depends(get_optional_user),
) -> list[EvaluationRunRead]:
    """List persisted evaluation runs ordered from newest to oldest."""
    stmt = (
        select(EvaluationRun)
        .order_by(EvaluationRun.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [EvaluationRunRead.model_validate(row) for row in rows]


@router.post("/run", response_model=EvaluationRunRead)
async def run_evaluation_suite(
    payload: EvaluationRunRequest = Body(default_factory=EvaluationRunRequest),
    db: AsyncSession = Depends(get_db),
    user: Optional[User] = Depends(get_optional_user),
) -> EvaluationRunRead:
    """Execute the offline or live CSV evaluation suite and persist the EvaluationRun."""
    runner, evals_dir = _load_eval_runner()
    datasets_dir = evals_dir / "datasets"
    started_at = datetime.now(timezone.utc)

    if payload.mode == "offline":
        report: dict[str, Any] = await asyncio.to_thread(
            runner.run_offline_eval,
            datasets_dir=datasets_dir,
            dataset_filter=payload.dataset_name,
        )
    else:
        target_api = payload.api_base_url or f"http://localhost:8000{settings.API_V1_PREFIX}"
        report = await asyncio.to_thread(
            runner.run_live_eval,
            api_base_url=target_api,
            datasets_dir=datasets_dir,
            dataset_filter=payload.dataset_name,
        )

    completed_at = datetime.now(timezone.utc)
    total_cases = int(report.get("total_cases", 0))
    passed_cases = int(report.get("passed_cases", 0))
    failed_cases = int(report.get("failed_cases", 0))
    status_value = "completed" if total_cases > 0 else "failed"

    run_label = payload.name or (
        f"{payload.mode.capitalize()} CSV Eval ({payload.dataset_name})"
    )

    eval_run = EvaluationRun(
        id=uuid.uuid4(),
        name=run_label,
        dataset_name=payload.dataset_name,
        total_cases=total_cases,
        passed_cases=passed_cases,
        failed_cases=failed_cases,
        avg_faithfulness=float(report.get("avg_faithfulness", 0.0)),
        avg_relevancy=float(report.get("avg_relevancy", 0.0)),
        avg_latency_ms=float(report.get("avg_latency_ms", 0.0)),
        status=status_value,
        results_json=list(report.get("results", [])),
        triggered_by=user.id if user is not None else None,
        created_at=started_at,
        completed_at=completed_at,
    )

    db.add(eval_run)
    await db.commit()
    await db.refresh(eval_run)
    return EvaluationRunRead.model_validate(eval_run)
