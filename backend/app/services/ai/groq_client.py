"""Async Groq provider client wrapping groq.AsyncGroq."""

import asyncio
import json
import re
from typing import Any, Optional, Tuple, Type

from pydantic import BaseModel, ValidationError as PydanticValidationError

from app.core.config import settings
from app.services.ai.types import (
    AIErrorCategory,
    AIProviderError,
    AIProviderName,
    TokenUsage,
    classify_ai_error,
)

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = _JSON_FENCE_RE.sub("", cleaned).strip()
    return cleaned


def _extract_groq_usage(response: Any) -> TokenUsage:
    usage = getattr(response, "usage", None)
    if usage is None:
        return TokenUsage()
    return TokenUsage(
        prompt_tokens=getattr(usage, "prompt_tokens", None),
        completion_tokens=getattr(usage, "completion_tokens", None),
        total_tokens=getattr(usage, "total_tokens", None),
    )


class GroqClient:
    """Async client for Groq email classification, email drafting, and fallback generation."""

    provider_name = AIProviderName.GROQ

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        sdk_client: Optional[Any] = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else settings.GROQ_API_KEY
        self._model = model or settings.GROQ_MODEL
        self._sdk_client = sdk_client

    @property
    def model(self) -> str:
        return self._model

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key and self._api_key.strip())

    def _get_client(self) -> Any:
        if not self.is_configured:
            raise AIProviderError(
                "GROQ_API_KEY is not configured",
                provider=self.provider_name,
                category=AIErrorCategory.CONFIG,
            )
        if self._sdk_client is None:
            from groq import AsyncGroq

            self._sdk_client = AsyncGroq(api_key=self._api_key)
        return self._sdk_client

    @staticmethod
    def _build_messages(prompt: str, system_prompt: Optional[str]) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})
        return messages

    async def generate_text(
        self,
        *,
        prompt: str,
        system_prompt: Optional[str] = None,
        temperature: float = 0.2,
        max_tokens: int = 2048,
        timeout_seconds: Optional[float] = None,
        model: Optional[str] = None,
    ) -> Tuple[str, TokenUsage, str]:
        """Generate text via Groq chat completions."""
        target_model = model or self._model
        timeout = timeout_seconds or settings.AI_REQUEST_TIMEOUT_SECONDS
        client = self._get_client()

        try:
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=target_model,
                    messages=self._build_messages(prompt, system_prompt),
                    temperature=temperature,
                    max_tokens=max_tokens,
                ),
                timeout=timeout,
            )
        except Exception as exc:
            raise classify_ai_error(exc, self.provider_name) from exc

        choices = getattr(response, "choices", None) or []
        content = ""
        if choices:
            message = getattr(choices[0], "message", None)
            content = (getattr(message, "content", None) or "").strip()

        if not content:
            raise AIProviderError(
                "Groq returned an empty response",
                provider=self.provider_name,
                category=AIErrorCategory.MODEL,
            )
        return content, _extract_groq_usage(response), target_model

    async def generate_structured(
        self,
        *,
        prompt: str,
        response_schema: Type[BaseModel],
        system_prompt: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 2048,
        timeout_seconds: Optional[float] = None,
        model: Optional[str] = None,
    ) -> Tuple[str, BaseModel, TokenUsage, str]:
        """Generate JSON output via Groq and validate it against a Pydantic schema."""
        target_model = model or self._model
        timeout = timeout_seconds or settings.AI_REQUEST_TIMEOUT_SECONDS
        client = self._get_client()

        schema_instruction = (
            f"Respond ONLY with a valid JSON object matching this JSON schema:\n"
            f"{json.dumps(response_schema.model_json_schema())}"
        )
        effective_system = (
            f"{system_prompt}\n\n{schema_instruction}" if system_prompt else schema_instruction
        )

        try:
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=target_model,
                    messages=self._build_messages(prompt, effective_system),
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format={"type": "json_object"},
                ),
                timeout=timeout,
            )
        except Exception as exc:
            raise classify_ai_error(exc, self.provider_name) from exc

        choices = getattr(response, "choices", None) or []
        raw_text = ""
        if choices:
            message = getattr(choices[0], "message", None)
            raw_text = _strip_json_fences(getattr(message, "content", None) or "")

        try:
            parsed = response_schema.model_validate_json(raw_text)
        except (PydanticValidationError, ValueError) as exc:
            raise AIProviderError(
                f"Groq structured output failed schema validation: {exc}",
                provider=self.provider_name,
                category=AIErrorCategory.VALIDATION,
                cause=exc,
            ) from exc

        return raw_text, parsed, _extract_groq_usage(response), target_model

    async def health_check(self, timeout_seconds: float = 8.0) -> dict[str, Any]:
        """Verify Groq configuration and optionally probe live API connectivity."""
        if not self.is_configured:
            return {
                "provider": self.provider_name.value,
                "configured": False,
                "model": self._model,
                "healthy": False,
                "error_category": AIErrorCategory.CONFIG.value,
                "message": "GROQ_API_KEY is missing",
            }
        try:
            text, _, used_model = await self.generate_text(
                prompt="Reply with OK.",
                temperature=0.0,
                max_tokens=8,
                timeout_seconds=timeout_seconds,
            )
            return {
                "provider": self.provider_name.value,
                "configured": True,
                "model": used_model,
                "healthy": bool(text),
                "error_category": None,
                "message": "OK",
            }
        except AIProviderError as exc:
            return {
                "provider": self.provider_name.value,
                "configured": True,
                "model": self._model,
                "healthy": False,
                "error_category": exc.category.value,
                "message": exc.message,
            }
