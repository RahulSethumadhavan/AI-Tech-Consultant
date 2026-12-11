"""Tests for AIProviderRouter routing table, error classification, retries, and explicit fallback."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from pydantic import BaseModel

from app.core.errors import ProviderFailureError
from app.models.telemetry import AIUsageLog
from app.services.ai.gemini_client import GeminiClient
from app.services.ai.groq_client import GroqClient
from app.services.ai.provider_router import AIProviderRouter
from app.services.ai.types import (
    ROUTING_TABLE,
    AIErrorCategory,
    AIProviderName,
    AIRequest,
    AITaskType,
    classify_ai_error,
)


class EmailTriageSchema(BaseModel):
    category: str
    urgency: str


class FakeStatusError(Exception):
    def __init__(self, message: str, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code


def test_routing_table_matches_phase3_spec() -> None:
    assert ROUTING_TABLE[AITaskType.EMAIL_CLASSIFY].primary == AIProviderName.GROQ
    assert ROUTING_TABLE[AITaskType.EMAIL_DRAFT].primary == AIProviderName.GROQ
    assert ROUTING_TABLE[AITaskType.RAG_QA].primary == AIProviderName.GEMINI
    assert ROUTING_TABLE[AITaskType.VISION_OCR].primary == AIProviderName.GEMINI
    assert ROUTING_TABLE[AITaskType.VISION_OCR].allow_fallback is False
    assert ROUTING_TABLE[AITaskType.MEETING_SUMMARY].primary == AIProviderName.GEMINI
    assert ROUTING_TABLE[AITaskType.REQUIREMENT_EXTRACTION].primary == AIProviderName.GEMINI
    assert ROUTING_TABLE[AITaskType.FEASIBILITY_ASSESSMENT].primary == AIProviderName.GEMINI
    assert ROUTING_TABLE[AITaskType.SCOPE_ESTIMATION].primary == AIProviderName.GEMINI
    assert ROUTING_TABLE[AITaskType.PROPOSAL_GENERATION].primary == AIProviderName.GEMINI


def test_error_taxonomy_classification() -> None:
    assert classify_ai_error(FakeStatusError("bad key", 401), AIProviderName.GEMINI).category == AIErrorCategory.AUTH
    assert classify_ai_error(FakeStatusError("rate limited", 429), AIProviderName.GROQ).category == AIErrorCategory.QUOTA
    assert classify_ai_error(httpx.ReadTimeout("timed out"), AIProviderName.GEMINI).category == AIErrorCategory.TIMEOUT
    assert classify_ai_error(httpx.ConnectError("dns fail"), AIProviderName.GROQ).category == AIErrorCategory.NETWORK
    assert classify_ai_error(FakeStatusError("model not found", 404), AIProviderName.GEMINI).category == AIErrorCategory.MODEL


async def test_email_classify_routes_to_groq_structured_and_logs_usage(mock_async_db: AsyncMock) -> None:
    groq_sdk = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(
                    return_value=SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(
                                    content='{"category": "technical_support", "urgency": "high"}'
                                )
                            )
                        ],
                        usage=SimpleNamespace(prompt_tokens=20, completion_tokens=10, total_tokens=30),
                    )
                )
            )
        )
    )
    gemini_sdk = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=AsyncMock())))

    router = AIProviderRouter(
        gemini_client=GeminiClient(api_key="gem-key", sdk_client=gemini_sdk),
        groq_client=GroqClient(api_key="groq-key", sdk_client=groq_sdk),
        persist_logs=True,
    )

    resp = await router.execute(
        AIRequest(
            task_type=AITaskType.EMAIL_CLASSIFY,
            prompt="Classify this client email",
            response_schema=EmailTriageSchema,
        ),
        db=mock_async_db,
    )

    assert resp.provider_used == AIProviderName.GROQ
    assert resp.fallback_used is False
    assert isinstance(resp.parsed_output, EmailTriageSchema)
    assert resp.parsed_output.category == "technical_support"
    assert resp.usage.total_tokens == 30
    assert gemini_sdk.aio.models.generate_content.await_count == 0
    assert mock_async_db.add.call_count == 1
    logged = mock_async_db.add.call_args[0][0]
    assert isinstance(logged, AIUsageLog)
    assert logged.status == "success"
    assert logged.provider == "groq"


async def test_retryable_network_error_retries_primary_without_fallback(mock_async_db: AsyncMock) -> None:
    gemini_generate = AsyncMock(
        side_effect=[
            httpx.ConnectError("transient socket reset"),
            SimpleNamespace(
                text="Grounded RAG answer [1].",
                usage_metadata=SimpleNamespace(
                    prompt_token_count=40, candidates_token_count=15, total_token_count=55
                ),
            ),
        ]
    )
    gemini_sdk = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=gemini_generate)))
    groq_sdk = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock())))

    router = AIProviderRouter(
        gemini_client=GeminiClient(api_key="gem-key", sdk_client=gemini_sdk),
        groq_client=GroqClient(api_key="groq-key", sdk_client=groq_sdk),
        max_retries=2,
        persist_logs=True,
    )

    resp = await router.execute(
        AIRequest(task_type=AITaskType.RAG_QA, prompt="What is our SLA?"),
        db=mock_async_db,
    )

    assert gemini_generate.await_count == 2
    assert resp.provider_used == AIProviderName.GEMINI
    assert resp.fallback_used is False
    assert resp.raw_text == "Grounded RAG answer [1]."
    assert groq_sdk.chat.completions.create.await_count == 0


async def test_explicit_fallback_from_gemini_to_groq_is_never_silent(mock_async_db: AsyncMock) -> None:
    gemini_generate = AsyncMock(side_effect=FakeStatusError("Invalid API key", 401))
    gemini_sdk = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=gemini_generate)))

    groq_create = AsyncMock(
        return_value=SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Fallback scope summary"))],
            usage=SimpleNamespace(prompt_tokens=12, completion_tokens=8, total_tokens=20),
        )
    )
    groq_sdk = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=groq_create)))

    router = AIProviderRouter(
        gemini_client=GeminiClient(api_key="bad-gem-key", sdk_client=gemini_sdk),
        groq_client=GroqClient(api_key="good-groq-key", sdk_client=groq_sdk),
        max_retries=2,
        persist_logs=True,
    )

    resp = await router.execute(
        AIRequest(task_type=AITaskType.MEETING_SUMMARY, prompt="Summarize discovery call"),
        db=mock_async_db,
    )

    # AUTH errors must NOT retry primary
    assert gemini_generate.await_count == 1
    assert groq_create.await_count == 1
    assert resp.provider_used == AIProviderName.GROQ
    assert resp.fallback_used is True
    assert resp.fallback_from == AIProviderName.GEMINI
    assert resp.fallback_reason is not None and "auth" in resp.fallback_reason

    # Two logs recorded: primary error + fallback_success
    assert mock_async_db.add.call_count == 2
    first_log = mock_async_db.add.call_args_list[0][0][0]
    second_log = mock_async_db.add.call_args_list[1][0][0]
    assert first_log.status == "error"
    assert first_log.error_type == "auth"
    assert second_log.status == "fallback_success"
    assert second_log.fallback_used is True
    assert second_log.fallback_from_provider == "gemini"


async def test_vision_ocr_does_not_fallback_to_groq(mock_async_db: AsyncMock) -> None:
    gemini_generate = AsyncMock(side_effect=FakeStatusError("Quota exceeded", 429))
    gemini_sdk = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=gemini_generate)))
    groq_sdk = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=AsyncMock())))

    router = AIProviderRouter(
        gemini_client=GeminiClient(api_key="gem-key", sdk_client=gemini_sdk),
        groq_client=GroqClient(api_key="groq-key", sdk_client=groq_sdk),
        max_retries=1,
        persist_logs=True,
    )

    with pytest.raises(ProviderFailureError) as exc_info:
        await router.execute(
            AIRequest(
                task_type=AITaskType.VISION_OCR,
                prompt="Extract text from diagram",
                image_bytes=b"fake-png-bytes",
                image_mime_type="image/png",
            ),
            db=mock_async_db,
        )

    assert exc_info.value.details["fallback_used"] is False
    assert groq_sdk.chat.completions.create.await_count == 0
