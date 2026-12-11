"""Provider and runtime settings router."""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.core.config import settings
from app.core.security import get_optional_user
from app.models.user import User
from app.schemas.common import ProviderHealthEntry, ProviderSettingsResponse
from app.services.ai.provider_router import ai_router

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("/providers", response_model=ProviderSettingsResponse)
async def get_provider_settings(
    _user: Optional[User] = Depends(get_optional_user),
) -> ProviderSettingsResponse:
    """Return non-secret Gemini/Groq configuration, embedding settings, and routing table."""
    health_map = await ai_router.check_providers_health(live=False)
    return ProviderSettingsResponse(
        gemini=ProviderHealthEntry(**health_map["gemini"]),
        groq=ProviderHealthEntry(**health_map["groq"]),
        embedding_model=settings.EMBEDDING_MODEL,
        embedding_dimension=settings.EMBEDDING_DIMENSION,
        routing_table=ai_router.get_routing_summary(),
    )


@router.post("/providers/check", response_model=ProviderSettingsResponse)
async def check_providers(
    live: bool = Query(default=True, description="Run live API connectivity probes"),
    _user: Optional[User] = Depends(get_optional_user),
) -> ProviderSettingsResponse:
    """Verify Gemini and Groq API key validity and live connectivity."""
    health_map = await ai_router.check_providers_health(live=live)
    return ProviderSettingsResponse(
        gemini=ProviderHealthEntry(**health_map["gemini"]),
        groq=ProviderHealthEntry(**health_map["groq"]),
        embedding_model=settings.EMBEDDING_MODEL,
        embedding_dimension=settings.EMBEDDING_DIMENSION,
        routing_table=ai_router.get_routing_summary(),
    )
