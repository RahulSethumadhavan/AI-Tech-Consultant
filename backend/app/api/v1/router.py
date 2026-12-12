"""Aggregated API v1 router."""

from fastapi import APIRouter

from app.api.v1 import (
    auth,
    dashboard,
    emails,
    evaluations,
    health,
    knowledge,
    scope,
    settings as settings_router,
    workspaces,
)

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(workspaces.router)
api_v1_router.include_router(settings_router.router)
api_v1_router.include_router(knowledge.router)
api_v1_router.include_router(emails.router)
api_v1_router.include_router(scope.router)
api_v1_router.include_router(dashboard.router)
api_v1_router.include_router(evaluations.router)
