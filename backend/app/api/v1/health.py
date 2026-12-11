"""Health check router reporting DB, pgvector, and AI provider configuration status."""

from fastapi import APIRouter

from app.core.config import settings
from app.core.database import check_database_health
from app.schemas.common import HealthResponse
from app.services.ai.provider_router import ai_router

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Return service health including PostgreSQL + pgvector check and AI provider config."""
    db_status = await check_database_health()
    provider_status = ai_router.get_provider_status()
    overall_status = (
        "ok"
        if db_status.get("connected") and db_status.get("pgvector_installed")
        else "degraded"
    )
    return HealthResponse(
        status=overall_status,
        environment=settings.ENVIRONMENT,
        version=settings.APP_VERSION,
        database=db_status,
        providers=provider_status,
    )
