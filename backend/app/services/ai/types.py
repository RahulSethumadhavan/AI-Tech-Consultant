"""Shared AI routing types, error taxonomy, and central routing table."""

import asyncio
from dataclasses import dataclass
from enum import Enum
from typing import Any, Optional, Type

import httpx
from pydantic import BaseModel, Field


class AIProviderName(str, Enum):
    GEMINI = "gemini"
    GROQ = "groq"


class AITaskType(str, Enum):
    EMAIL_CLASSIFY = "email_classify"
    EMAIL_DRAFT = "email_draft"
    RAG_QA = "rag_qa"
    VISION_OCR = "vision_ocr"
    MEETING_SUMMARY = "meeting_summary"
    REQUIREMENT_EXTRACTION = "requirement_extraction"
    FEASIBILITY_ASSESSMENT = "feasibility_assessment"
    SCOPE_ESTIMATION = "scope_estimation"
    PROPOSAL_GENERATION = "proposal_generation"
    GENERAL_TEXT = "general_text"


class AIErrorCategory(str, Enum):
    QUOTA = "quota"
    NETWORK = "network"
    AUTH = "auth"
    TIMEOUT = "timeout"
    MODEL = "model"
    VALIDATION = "validation"
    CONFIG = "config"
    UNKNOWN = "unknown"


RETRYABLE_CATEGORIES: frozenset[AIErrorCategory] = frozenset(
    {AIErrorCategory.NETWORK, AIErrorCategory.TIMEOUT, AIErrorCategory.QUOTA}
)


@dataclass(frozen=True)
class RouteSpec:
    """Routing rule defining primary and optional fallback provider per task type."""

    primary: AIProviderName
    fallback: Optional[AIProviderName] = None
    allow_fallback: bool = True


ROUTING_TABLE: dict[AITaskType, RouteSpec] = {
    AITaskType.EMAIL_CLASSIFY: RouteSpec(
        primary=AIProviderName.GROQ,
        fallback=AIProviderName.GEMINI,
        allow_fallback=True,
    ),
    AITaskType.EMAIL_DRAFT: RouteSpec(
        primary=AIProviderName.GROQ,
        fallback=AIProviderName.GEMINI,
        allow_fallback=True,
    ),
    AITaskType.RAG_QA: RouteSpec(
        primary=AIProviderName.GEMINI,
        fallback=AIProviderName.GROQ,
        allow_fallback=True,
    ),
    AITaskType.VISION_OCR: RouteSpec(
        primary=AIProviderName.GEMINI,
        fallback=None,
        allow_fallback=False,
    ),
    AITaskType.MEETING_SUMMARY: RouteSpec(
        primary=AIProviderName.GEMINI,
        fallback=AIProviderName.GROQ,
        allow_fallback=True,
    ),
    AITaskType.REQUIREMENT_EXTRACTION: RouteSpec(
        primary=AIProviderName.GEMINI,
        fallback=AIProviderName.GROQ,
        allow_fallback=True,
    ),
    AITaskType.FEASIBILITY_ASSESSMENT: RouteSpec(
        primary=AIProviderName.GEMINI,
        fallback=AIProviderName.GROQ,
        allow_fallback=True,
    ),
    AITaskType.SCOPE_ESTIMATION: RouteSpec(
        primary=AIProviderName.GEMINI,
        fallback=AIProviderName.GROQ,
        allow_fallback=True,
    ),
    AITaskType.PROPOSAL_GENERATION: RouteSpec(
        primary=AIProviderName.GEMINI,
        fallback=AIProviderName.GROQ,
        allow_fallback=True,
    ),
    AITaskType.GENERAL_TEXT: RouteSpec(
        primary=AIProviderName.GEMINI,
        fallback=AIProviderName.GROQ,
        allow_fallback=True,
    ),
}


class AIProviderError(Exception):
    """Normalized exception raised by Gemini/Groq clients and AIProviderRouter."""

    def __init__(
        self,
        message: str,
        *,
        provider: AIProviderName,
        category: AIErrorCategory,
        status_code: Optional[int] = None,
        retryable: Optional[bool] = None,
        cause: Optional[Exception] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.category = category
        self.status_code = status_code
        self.retryable = (
            retryable if retryable is not None else category in RETRYABLE_CATEGORIES
        )
        self.cause = cause


class TokenUsage(BaseModel):
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None


class AIRequest(BaseModel):
    task_type: AITaskType
    prompt: str = Field(min_length=1)
    system_prompt: Optional[str] = None
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2048, ge=1, le=32768)
    timeout_seconds: Optional[float] = Field(default=None, gt=0.0)
    image_bytes: Optional[bytes] = None
    image_mime_type: Optional[str] = None
    response_schema: Optional[Type[BaseModel]] = None
    user_id: Optional[str] = None
    request_id: Optional[str] = None


class AIResponse(BaseModel):
    task_type: AITaskType
    provider_used: AIProviderName
    model_used: str
    raw_text: str
    parsed_output: Optional[Any] = None
    fallback_used: bool = False
    fallback_from: Optional[AIProviderName] = None
    fallback_reason: Optional[str] = None
    latency_ms: int = 0
    usage: TokenUsage = Field(default_factory=TokenUsage)


def classify_ai_error(exc: Exception, provider: AIProviderName) -> AIProviderError:
    """Map raw SDK, HTTP, and timeout exceptions into the normalized AIErrorCategory taxonomy."""
    if isinstance(exc, AIProviderError):
        return exc

    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException)):
        return AIProviderError(
            f"{provider.value} request timed out: {exc}",
            provider=provider,
            category=AIErrorCategory.TIMEOUT,
            cause=exc,
        )

    if isinstance(exc, (httpx.ConnectError, httpx.NetworkError, ConnectionError, OSError)):
        return AIProviderError(
            f"{provider.value} network error: {exc}",
            provider=provider,
            category=AIErrorCategory.NETWORK,
            cause=exc,
        )

    status_code = getattr(exc, "status_code", None)
    if status_code is None:
        response = getattr(exc, "response", None)
        status_code = getattr(response, "status_code", None)

    msg = str(exc)
    lower_msg = msg.lower()

    if status_code in (401, 403) or any(
        token in lower_msg for token in ("api key", "unauthorized", "invalid_api_key", "permission denied", "authentication")
    ):
        return AIProviderError(
            f"{provider.value} authentication failed: {msg}",
            provider=provider,
            category=AIErrorCategory.AUTH,
            status_code=status_code,
            cause=exc,
        )

    if status_code == 429 or any(
        token in lower_msg for token in ("rate limit", "quota", "resource_exhausted", "too many requests")
    ):
        return AIProviderError(
            f"{provider.value} quota or rate limit exceeded: {msg}",
            provider=provider,
            category=AIErrorCategory.QUOTA,
            status_code=status_code or 429,
            cause=exc,
        )

    if status_code in (408, 504) or "timeout" in lower_msg or "timed out" in lower_msg:
        return AIProviderError(
            f"{provider.value} timed out: {msg}",
            provider=provider,
            category=AIErrorCategory.TIMEOUT,
            status_code=status_code,
            cause=exc,
        )

    if status_code in (400, 404) or any(
        token in lower_msg for token in ("model_not_found", "model not found", "unsupported model", "invalid model")
    ):
        return AIProviderError(
            f"{provider.value} model/request error: {msg}",
            provider=provider,
            category=AIErrorCategory.MODEL,
            status_code=status_code,
            cause=exc,
        )

    if status_code is not None and status_code >= 500:
        return AIProviderError(
            f"{provider.value} upstream service error ({status_code}): {msg}",
            provider=provider,
            category=AIErrorCategory.NETWORK,
            status_code=status_code,
            cause=exc,
        )

    return AIProviderError(
        f"{provider.value} unexpected error: {msg}",
        provider=provider,
        category=AIErrorCategory.UNKNOWN,
        status_code=status_code,
        cause=exc,
    )
