"""Email Assistant services for parsing, classification, KB-grounded drafting, and approval workflow."""

from app.services.email.assistant import (
    EMAIL_CATEGORIES,
    DraftValidationResult,
    EmailAssistantService,
    EmailClassificationOutput,
    EmailDraftOutput,
    validate_email_draft,
)
from app.services.email.parser import ParsedEmail, parse_email_bytes, parse_manual_email

__all__ = [
    "EMAIL_CATEGORIES",
    "DraftValidationResult",
    "EmailAssistantService",
    "EmailClassificationOutput",
    "EmailDraftOutput",
    "ParsedEmail",
    "parse_email_bytes",
    "parse_manual_email",
    "validate_email_draft",
]
