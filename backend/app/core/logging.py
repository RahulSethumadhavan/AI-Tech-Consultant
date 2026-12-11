"""Safe structured logging with automatic secret masking."""

import json
import logging
import re
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any, Optional

from app.core.config import settings

request_id_ctx: ContextVar[Optional[str]] = ContextVar("request_id", default=None)

_SECRET_PATTERNS = [
    re.compile(r"(AIza[0-9A-Za-z\-_]{12,})"),
    re.compile(r"(gsk_[0-9A-Za-z\-_]{12,})"),
    re.compile(r"(Bearer\s+[0-9A-Za-z\.\-_]{12,})", re.IGNORECASE),
    re.compile(r"(postgresql(?:\+\w+)?://[^:]+:)([^@]+)(@)", re.IGNORECASE),
]


def mask_secrets(text: str) -> str:
    """Redact known API key, token, and database credential patterns from text."""
    if not text:
        return text

    masked = text
    for pattern in _SECRET_PATTERNS:
        if pattern.groups == 3:
            masked = pattern.sub(r"\1***REDACTED***\3", masked)
        else:
            masked = pattern.sub("***REDACTED***", masked)

    for secret_value in (
        settings.GEMINI_API_KEY,
        settings.GROQ_API_KEY,
        settings.JWT_SECRET,
        settings.CRAWL_API_TOKEN,
        settings.POSTGRES_PASSWORD,
    ):
        if secret_value and len(secret_value) >= 6 and secret_value in masked:
            masked = masked.replace(secret_value, "***REDACTED***")

    return masked


class SecretMaskingFilter(logging.Filter):
    """Logging filter that masks sensitive tokens in log messages and args."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = mask_secrets(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: mask_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    mask_secrets(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Emit structured JSON log lines suitable for container and local logs."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": mask_secrets(record.getMessage()),
        }
        req_id = request_id_ctx.get()
        if req_id:
            payload["request_id"] = req_id

        extra_fields = getattr(record, "extra_fields", None)
        if isinstance(extra_fields, dict):
            for key, value in extra_fields.items():
                payload[key] = mask_secrets(value) if isinstance(value, str) else value

        if record.exc_info:
            payload["exception"] = mask_secrets(self.formatException(record.exc_info))

        return json.dumps(payload, default=str)


def setup_logging(level: Optional[str] = None) -> None:
    """Configure root logger with structured JSON formatting and secret masking."""
    log_level = getattr(logging, (level or settings.LOG_LEVEL).upper(), logging.INFO)
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    handler = logging.StreamHandler()
    handler.setLevel(log_level)
    handler.setFormatter(StructuredJsonFormatter())
    handler.addFilter(SecretMaskingFilter())

    root_logger.handlers.clear()
    root_logger.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    """Return a named logger."""
    return logging.getLogger(name)
