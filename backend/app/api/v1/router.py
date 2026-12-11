"""Aggregated API v1 router."""

from fastapi import APIRouter

from app.api.v1 import auth, health, settings as settings_router

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(settings_router.router)
