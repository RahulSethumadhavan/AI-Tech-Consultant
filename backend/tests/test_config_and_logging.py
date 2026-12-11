"""Tests for configuration settings and secret-masking structured logging."""

import json
import logging

from app.core.config import Settings
from app.core.logging import SecretMaskingFilter, StructuredJsonFormatter, mask_secrets, request_id_ctx


def test_settings_match_env_example_defaults() -> None:
    cfg = Settings(_env_file=None)
    assert cfg.POSTGRES_USER == "consultant"
    assert cfg.POSTGRES_DB == "ai_tech_consultant"
    assert cfg.GEMINI_MODEL == "gemini-2.5-flash"
    assert cfg.GROQ_MODEL == "llama-3.3-70b-versatile"
    assert cfg.EMBEDDING_MODEL == "BAAI/bge-small-en-v1.5"
    assert cfg.EMBEDDING_DIMENSION == 384
    assert cfg.EMBEDDING_BATCH_SIZE == 32
    assert cfg.JWT_ALGORITHM == "HS256"
    assert cfg.JWT_EXPIRE_MINUTES == 1440
    assert cfg.MAX_UPLOAD_SIZE_MB == 25
    assert cfg.max_upload_size_bytes == 25 * 1024 * 1024
    assert cfg.EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD == 5
    assert cfg.cors_origins_list == ["http://localhost:3000", "http://127.0.0.1:3000"]


def test_mask_secrets_redacts_api_keys_bearer_and_db_password() -> None:
    raw = (
        "Failed calling Gemini with AIzaSyDummySecretKey123456789 and "
        "Groq gsk_DummyGroqSecretToken123456789 "
        "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.abc.def "
        "postgresql+asyncpg://consultant:supersecretpass@db:5432/ai_tech_consultant"
    )
    masked = mask_secrets(raw)
    assert "AIzaSyDummySecretKey" not in masked
    assert "gsk_DummyGroqSecretToken" not in masked
    assert "eyJhbGciOiJIUzI1NiIs" not in masked
    assert "supersecretpass" not in masked
    assert "***REDACTED***" in masked


def test_structured_json_formatter_masks_and_includes_request_id() -> None:
    token = request_id_ctx.set("req-12345")
    try:
        formatter = StructuredJsonFormatter()
        filt = SecretMaskingFilter()
        record = logging.LogRecord(
            name="app.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Using token AIzaSySecretKey1234567890",
            args=(),
            exc_info=None,
        )
        filt.filter(record)
        formatted = formatter.format(record)
        parsed = json.loads(formatted)
        assert parsed["request_id"] == "req-12345"
        assert "AIzaSySecretKey" not in parsed["message"]
        assert "***REDACTED***" in parsed["message"]
    finally:
        request_id_ctx.reset(token)
