"""Central AI provider router with bounded retries, explicit fallback, and telemetry logging."""

import time
import uuid
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from tenacity import AsyncRetrying, retry_if_exception, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.errors import ProviderFailureError
from app.core.logging import get_logger, mask_secrets, request_id_ctx
from app.models.telemetry import AIUsageLog
from app.services.ai.gemini_client import GeminiClient
from app.services.ai.groq_client import GroqClient
from app.services.ai.types import (
    ROUTING_TABLE,
    AIErrorCategory,
    AIProviderError,
    AIProviderName,
    AIRequest,
    AIResponse,
    AITaskType,
    RouteSpec,
    TokenUsage,
)

logger = get_logger(__name__)


def _is_retryable_ai_error(exc: BaseException) -> bool:
    return isinstance(exc, AIProviderError) and exc.retryable


class AIProviderRouter:
    """Routes AI tasks to Gemini or Groq with bounded retries, explicit fallback, and DB telemetry."""

    def __init__(
        self,
        *,
        gemini_client: Optional[GeminiClient] = None,
        groq_client: Optional[GroqClient] = None,
        max_retries: Optional[int] = None,
        persist_logs: bool = True,
    ) -> None:
        self.gemini = gemini_client or GeminiClient()
        self.groq = groq_client or GroqClient()
        self.max_retries = max_retries if max_retries is not None else settings.AI_MAX_RETRIES
        self.persist_logs = persist_logs

    def get_client(self, provider: AIProviderName) -> GeminiClient | GroqClient:
        if provider == AIProviderName.GEMINI:
            return self.gemini
        return self.groq

    @staticmethod
    def get_route(task_type: AITaskType) -> RouteSpec:
        return ROUTING_TABLE[task_type]

    def get_routing_summary(self) -> dict[str, dict[str, Any]]:
        """Return serializable routing table for settings inspection."""
        return {
            task.value: {
                "primary": spec.primary.value,
                "fallback": spec.fallback.value if spec.fallback else None,
                "allow_fallback": spec.allow_fallback,
            }
            for task, spec in ROUTING_TABLE.items()
        }

    def get_provider_status(self) -> dict[str, dict[str, Any]]:
        """Return non-secret configuration status for both providers."""
        return {
            "gemini": {
                "provider": "gemini",
                "configured": self.gemini.is_configured,
                "model": self.gemini.model,
            },
            "groq": {
                "provider": "groq",
                "configured": self.groq.is_configured,
                "model": self.groq.model,
            },
        }

    async def check_providers_health(self, *, live: bool = False) -> dict[str, Any]:
        """Return configured status or execute live health checks on Gemini and Groq."""
        if not live:
            return {
                "gemini": {
                    "provider": "gemini",
                    "configured": self.gemini.is_configured,
                    "model": self.gemini.model,
                    "healthy": None,
                    "error_category": None if self.gemini.is_configured else AIErrorCategory.CONFIG.value,
                    "message": "Configured" if self.gemini.is_configured else "GEMINI_API_KEY is missing",
                },
                "groq": {
                    "provider": "groq",
                    "configured": self.groq.is_configured,
                    "model": self.groq.model,
                    "healthy": None,
                    "error_category": None if self.groq.is_configured else AIErrorCategory.CONFIG.value,
                    "message": "Configured" if self.groq.is_configured else "GROQ_API_KEY is missing",
                },
            }

        t0 = time.perf_counter()
        gemini_health = await self.gemini.health_check()
        gemini_health["latency_ms"] = int((time.perf_counter() - t0) * 1000)

        t1 = time.perf_counter()
        groq_health = await self.groq.health_check()
        groq_health["latency_ms"] = int((time.perf_counter() - t1) * 1000)

        return {"gemini": gemini_health, "groq": groq_health}

    async def _execute_with_retry(
        self,
        provider: AIProviderName,
        request: AIRequest,
    ) -> tuple[str, Any, TokenUsage, str]:
        """Run a single provider call with bounded tenacity retry for retryable errors."""
        client = self.get_client(provider)

        if not client.is_configured:
            raise AIProviderError(
                f"{provider.value} API key is not configured",
                provider=provider,
                category=AIErrorCategory.CONFIG,
            )

        if request.image_bytes is not None and provider != AIProviderName.GEMINI:
            raise AIProviderError(
                "Vision analysis is only supported on Gemini",
                provider=provider,
                category=AIErrorCategory.MODEL,
            )

        attempts = max(1, self.max_retries + 1)
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(attempts),
            wait=wait_exponential(multiplier=0.25, min=0.25, max=2.0),
            retry=retry_if_exception(_is_retryable_ai_error),
            reraise=True,
        ):
            with attempt:
                if request.image_bytes is not None:
                    assert isinstance(client, GeminiClient)
                    raw_text, usage, model_used = await client.analyze_image(
                        prompt=request.prompt,
                        image_bytes=request.image_bytes,
                        mime_type=request.image_mime_type or "image/png",
                        system_prompt=request.system_prompt,
                        temperature=request.temperature,
                        max_tokens=request.max_tokens,
                        timeout_seconds=request.timeout_seconds,
                    )
                    return raw_text, None, usage, model_used

                if request.response_schema is not None:
                    raw_text, parsed, usage, model_used = await client.generate_structured(
                        prompt=request.prompt,
                        response_schema=request.response_schema,
                        system_prompt=request.system_prompt,
                        temperature=request.temperature,
                        max_tokens=request.max_tokens,
                        timeout_seconds=request.timeout_seconds,
                    )
                    return raw_text, parsed, usage, model_used

                raw_text, usage, model_used = await client.generate_text(
                    prompt=request.prompt,
                    system_prompt=request.system_prompt,
                    temperature=request.temperature,
                    max_tokens=request.max_tokens,
                    timeout_seconds=request.timeout_seconds,
                )
                return raw_text, None, usage, model_used

        raise AssertionError("Unreachable retry loop exit")  # pragma: no cover

    async def _record_usage_log(
        self,
        *,
        db: Optional[AsyncSession],
        task_type: AITaskType,
        provider: AIProviderName,
        model: str,
        status: str,
        latency_ms: int,
        fallback_used: bool = False,
        fallback_from: Optional[AIProviderName] = None,
        error_type: Optional[str] = None,
        error_message: Optional[str] = None,
        usage: Optional[TokenUsage] = None,
        request_id: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> None:
        """Persist AI usage telemetry to ai_usage_logs without breaking responses on DB unavailability."""
        if not self.persist_logs:
            return

        parsed_user_id: Optional[uuid.UUID] = None
        if user_id:
            try:
                parsed_user_id = uuid.UUID(user_id)
            except ValueError:
                parsed_user_id = None

        log_row = AIUsageLog(
            task_type=task_type.value,
            provider=provider.value,
            model=model,
            fallback_used=fallback_used,
            fallback_from_provider=fallback_from.value if fallback_from else None,
            status=status,
            error_type=error_type,
            error_message=mask_secrets(error_message) if error_message else None,
            prompt_tokens=usage.prompt_tokens if usage else None,
            completion_tokens=usage.completion_tokens if usage else None,
            total_tokens=usage.total_tokens if usage else None,
            latency_ms=latency_ms,
            request_id=request_id or request_id_ctx.get(),
            user_id=parsed_user_id,
        )

        try:
            if db is not None:
                db.add(log_row)
                await db.commit()
            else:
                async with AsyncSessionLocal() as session:
                    session.add(log_row)
                    await session.commit()
        except Exception as exc:
            logger.warning(
                "Skipping ai_usage_logs persistence due to DB error: %s",
                mask_secrets(str(exc)),
            )

    async def execute(
        self,
        request: AIRequest,
        *,
        db: Optional[AsyncSession] = None,
    ) -> AIResponse:
        """Dispatch an AIRequest through the routing table with explicit fallback and logging."""
        route = self.get_route(request.task_type)
        primary = route.primary
        primary_client = self.get_client(primary)
        start_primary = time.perf_counter()

        try:
            raw_text, parsed, usage, model_used = await self._execute_with_retry(primary, request)
            latency_ms = int((time.perf_counter() - start_primary) * 1000)

            await self._record_usage_log(
                db=db,
                task_type=request.task_type,
                provider=primary,
                model=model_used,
                status="success",
                latency_ms=latency_ms,
                fallback_used=False,
                usage=usage,
                request_id=request.request_id,
                user_id=request.user_id,
            )

            return AIResponse(
                task_type=request.task_type,
                provider_used=primary,
                model_used=model_used,
                raw_text=raw_text,
                parsed_output=parsed,
                fallback_used=False,
                latency_ms=latency_ms,
                usage=usage,
            )
        except AIProviderError as primary_err:
            primary_latency_ms = int((time.perf_counter() - start_primary) * 1000)
            await self._record_usage_log(
                db=db,
                task_type=request.task_type,
                provider=primary,
                model=primary_client.model,
                status="error",
                latency_ms=primary_latency_ms,
                fallback_used=False,
                error_type=primary_err.category.value,
                error_message=primary_err.message,
                request_id=request.request_id,
                user_id=request.user_id,
            )

            can_fallback = (
                route.allow_fallback
                and route.fallback is not None
                and request.image_bytes is None
            )

            if not can_fallback:
                raise ProviderFailureError(
                    f"AI task '{request.task_type.value}' failed on {primary.value}: {primary_err.message}",
                    details={
                        "task_type": request.task_type.value,
                        "provider": primary.value,
                        "error_category": primary_err.category.value,
                        "fallback_used": False,
                    },
                ) from primary_err

            fallback = route.fallback
            assert fallback is not None
            fallback_client = self.get_client(fallback)
            fallback_reason = f"{primary.value} failed ({primary_err.category.value}): {primary_err.message}"

            logger.warning(
                "Explicit AI provider fallback triggered",
                extra={
                    "extra_fields": {
                        "task_type": request.task_type.value,
                        "from_provider": primary.value,
                        "to_provider": fallback.value,
                        "error_category": primary_err.category.value,
                    }
                },
            )

            start_fallback = time.perf_counter()
            try:
                raw_text, parsed, usage, model_used = await self._execute_with_retry(
                    fallback, request
                )
                fallback_latency_ms = int((time.perf_counter() - start_fallback) * 1000)

                await self._record_usage_log(
                    db=db,
                    task_type=request.task_type,
                    provider=fallback,
                    model=model_used,
                    status="fallback_success",
                    latency_ms=fallback_latency_ms,
                    fallback_used=True,
                    fallback_from=primary,
                    usage=usage,
                    request_id=request.request_id,
                    user_id=request.user_id,
                )

                return AIResponse(
                    task_type=request.task_type,
                    provider_used=fallback,
                    model_used=model_used,
                    raw_text=raw_text,
                    parsed_output=parsed,
                    fallback_used=True,
                    fallback_from=primary,
                    fallback_reason=mask_secrets(fallback_reason),
                    latency_ms=fallback_latency_ms,
                    usage=usage,
                )
            except AIProviderError as fallback_err:
                fallback_latency_ms = int((time.perf_counter() - start_fallback) * 1000)
                await self._record_usage_log(
                    db=db,
                    task_type=request.task_type,
                    provider=fallback,
                    model=fallback_client.model,
                    status="error",
                    latency_ms=fallback_latency_ms,
                    fallback_used=True,
                    fallback_from=primary,
                    error_type=fallback_err.category.value,
                    error_message=fallback_err.message,
                    request_id=request.request_id,
                    user_id=request.user_id,
                )
                raise ProviderFailureError(
                    f"AI task '{request.task_type.value}' failed on primary ({primary.value}) and fallback ({fallback.value})",
                    details={
                        "task_type": request.task_type.value,
                        "primary_provider": primary.value,
                        "primary_error_category": primary_err.category.value,
                        "fallback_provider": fallback.value,
                        "fallback_error_category": fallback_err.category.value,
                    },
                ) from fallback_err


ai_router = AIProviderRouter()
