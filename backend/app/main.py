"""FastAPI application entrypoint with lifespan seeding, CORS, request IDs, and error handlers."""

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.errors import register_exception_handlers
from app.core.logging import get_logger, request_id_ctx, setup_logging
from app.core.security import ensure_default_consultant

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize logging, storage directory, and optional default consultant seed."""
    setup_logging()
    settings.storage_path.mkdir(parents=True, exist_ok=True)

    try:
        async with AsyncSessionLocal() as session:
            await ensure_default_consultant(session)
            logger.info("Verified default consultant account")
    except Exception as exc:
        logger.warning(
            "Skipping startup consultant seed (database unavailable): %s",
            exc,
        )

    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)

    register_exception_handlers(app)
    app.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
