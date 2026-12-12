"""Async Gemini provider client wrapping google-genai SDK."""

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


def _extract_gemini_usage(response: Any) -> TokenUsage:
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return TokenUsage()
    prompt_tokens = getattr(meta, "prompt_token_count", None)
    completion_tokens = getattr(meta, "candidates_token_count", None)
    total_tokens = getattr(meta, "total_token_count", None)
    return TokenUsage(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
    )


class GeminiClient:
    """Async client for Gemini text generation, structured JSON, and Gemini Vision."""

    provider_name = AIProviderName.GEMINI

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        sdk_client: Optional[Any] = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self._model = model or settings.GEMINI_MODEL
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
                "GEMINI_API_KEY is not configured",
                provider=self.provider_name,
                category=AIErrorCategory.CONFIG,
            )
        if self._sdk_client is None:
            from google import genai

            self._sdk_client = genai.Client(api_key=self._api_key)
        return self._sdk_client

    async def _call_generate_content(
        self,
        client: Any,
        *,
        model: str,
        contents: Any,
        config: Any,
        timeout: float,
    ) -> Any:
        """Invoke sync SDK in a thread for real clients (faster IPv4/DNS64) or aio for injected mocks."""
        aio_mod = getattr(getattr(client, "aio", None), "models", None)
        sync_mod = getattr(client, "models", None)
        if aio_mod is not None and self._sdk_client is not None:
            return await asyncio.wait_for(
                aio_mod.generate_content(
                    model=model,
                    contents=contents,
                    config=config,
                ),
                timeout=timeout,
            )
        if sync_mod is not None and hasattr(sync_mod, "generate_content"):
            return await asyncio.wait_for(
                asyncio.to_thread(
                    sync_mod.generate_content,
                    model=model,
                    contents=contents,
                    config=config,
                ),
                timeout=timeout,
            )
        return await asyncio.wait_for(
            client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            ),
            timeout=timeout,
        )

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
        """Generate plain text or markdown using Gemini."""
        target_model = model or self._model
        timeout = timeout_seconds or settings.AI_REQUEST_TIMEOUT_SECONDS
        client = self._get_client()

        try:
            from google.genai import types

            config = types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                system_instruction=system_prompt,
            )
            response = await self._call_generate_content(
                client,
                model=target_model,
                contents=prompt,
                config=config,
                timeout=timeout,
            )
        except Exception as exc:
            raise classify_ai_error(exc, self.provider_name) from exc

        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise AIProviderError(
                "Gemini returned an empty response",
                provider=self.provider_name,
                category=AIErrorCategory.MODEL,
            )
        return text, _extract_gemini_usage(response), target_model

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
        """Generate structured JSON validated against a Pydantic response_schema."""
        target_model = model or self._model
        timeout = timeout_seconds or settings.AI_REQUEST_TIMEOUT_SECONDS
        client = self._get_client()

        schema_instruction = (
            f"Respond ONLY with valid JSON matching this JSON schema:\n"
            f"{json.dumps(response_schema.model_json_schema())}"
        )
        effective_system = (
            f"{system_prompt}\n\n{schema_instruction}" if system_prompt else schema_instruction
        )

        try:
            from google.genai import types

            config = types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                system_instruction=effective_system,
                response_mime_type="application/json",
            )
            response = await self._call_generate_content(
                client,
                model=target_model,
                contents=prompt,
                config=config,
                timeout=timeout,
            )
        except Exception as exc:
            raise classify_ai_error(exc, self.provider_name) from exc

        raw_text = _strip_json_fences(getattr(response, "text", None) or "")
        try:
            parsed = response_schema.model_validate_json(raw_text)
        except (PydanticValidationError, ValueError) as exc:
            raise AIProviderError(
                f"Gemini structured output failed schema validation: {exc}",
                provider=self.provider_name,
                category=AIErrorCategory.VALIDATION,
                cause=exc,
            ) from exc

        return raw_text, parsed, _extract_gemini_usage(response), target_model

    async def analyze_image(
        self,
        *,
        prompt: str,
        image_bytes: bytes,
        mime_type: str = "image/png",
        system_prompt: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 2048,
        timeout_seconds: Optional[float] = None,
        model: Optional[str] = None,
    ) -> Tuple[str, TokenUsage, str]:
        """Analyze an image or scanned document page using Gemini Vision."""
        target_model = model or self._model
        timeout = timeout_seconds or settings.AI_REQUEST_TIMEOUT_SECONDS
        client = self._get_client()

        try:
            from google.genai import types

            image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
            config = types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
                system_instruction=system_prompt,
            )
            response = await self._call_generate_content(
                client,
                model=target_model,
                contents=[prompt, image_part],
                config=config,
                timeout=timeout,
            )
        except Exception as exc:
            raise classify_ai_error(exc, self.provider_name) from exc

        text = (getattr(response, "text", None) or "").strip()
        if not text:
            raise AIProviderError(
                "Gemini Vision returned an empty response",
                provider=self.provider_name,
                category=AIErrorCategory.MODEL,
            )
        return text, _extract_gemini_usage(response), target_model

    async def health_check(self, timeout_seconds: float = 8.0) -> dict[str, Any]:
        """Verify Gemini configuration and optionally probe live API connectivity."""
        if not self.is_configured:
            return {
                "provider": self.provider_name.value,
                "configured": False,
                "model": self._model,
                "healthy": False,
                "error_category": AIErrorCategory.CONFIG.value,
                "message": "GEMINI_API_KEY is missing",
            }
        try:
            text, _, used_model = await self.generate_text(
                prompt="Reply with OK.",
                temperature=0.0,
                max_tokens=256,
                timeout_seconds=max(timeout_seconds, 12.0),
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
