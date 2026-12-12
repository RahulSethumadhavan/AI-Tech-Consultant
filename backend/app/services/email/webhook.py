"""Inbound email webhook parsers (Postmark, SendGrid Inbound Parse, Generic JSON) and auth."""

import hmac
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Mapping, Optional

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import AuthenticationError, ValidationError
from app.models.organization import Organization
from app.services.email.parser import (
    ParsedEmail,
    _clean_text,
    _extract_address,
    _strip_html,
    parse_email_bytes,
)

_MESSAGE_ID_HEADER_RE = re.compile(r"^Message-ID:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_PLUS_ALIAS_RE = re.compile(r"^[^+]+?\+([a-z0-9-]+)@", re.IGNORECASE)


def verify_inbound_webhook_secret(request: Request) -> None:
    """Verify webhook shared secret via X-Webhook-Token or Authorization: Bearer."""
    expected = (settings.INBOUND_EMAIL_WEBHOOK_SECRET or "").strip()
    if not expected:
        if settings.ENVIRONMENT.lower() in {"development", "dev", "local", "test"}:
            return
        raise AuthenticationError(
            "Inbound email webhook secret is not configured for production"
        )

    header_token = (
        request.headers.get("X-Webhook-Token")
        or request.headers.get("X-Postmark-Token")
        or ""
    ).strip()
    if not header_token:
        auth_header = request.headers.get("Authorization", "").strip()
        if auth_header.lower().startswith("bearer "):
            header_token = auth_header[7:].strip()

    if not header_token:
        query_token = (request.query_params.get("token") or "").strip()
        header_token = query_token

    if not header_token or not hmac.compare_digest(header_token, expected):
        raise AuthenticationError("Invalid inbound email webhook token")


def _parse_date_safe(raw: Any) -> Optional[datetime]:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = parsedate_to_datetime(raw.strip())
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        try:
            dt = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except Exception:
            return None


def parse_postmark_webhook(payload: Mapping[str, Any]) -> tuple[ParsedEmail, str]:
    """Normalize a Postmark Inbound Webhook JSON payload into ParsedEmail."""
    from_full = payload.get("FromFull") if isinstance(payload.get("FromFull"), Mapping) else {}
    sender_name = (from_full.get("Name") or payload.get("FromName") or "").strip() or None
    sender_email = (from_full.get("Email") or "").strip().lower()
    if not sender_email:
        parsed_name, parsed_addr = _extract_address(str(payload.get("From") or ""))
        sender_email = parsed_addr or ""
        sender_name = sender_name or parsed_name
    if not sender_email:
        raise ValidationError("Postmark webhook payload missing sender email")

    to_full = payload.get("ToFull") if isinstance(payload.get("ToFull"), list) else []
    recipient_email: Optional[str] = None
    if to_full and isinstance(to_full[0], Mapping):
        recipient_email = (to_full[0].get("Email") or "").strip().lower() or None
    if not recipient_email and payload.get("To"):
        _, recipient_email = _extract_address(str(payload.get("To")))

    subject = str(payload.get("Subject") or "(No Subject)").strip() or "(No Subject)"
    text_body = str(payload.get("TextBody") or "").strip()
    html_body = str(payload.get("HtmlBody") or "").strip()
    raw_body = _clean_text(text_body) if text_body else _strip_html(html_body)
    if not raw_body:
        raise ValidationError("Postmark webhook payload has an empty email body")

    message_id = str(payload.get("MessageID") or "").strip() or None
    if not message_id and isinstance(payload.get("Headers"), list):
        for h in payload["Headers"]:
            if isinstance(h, Mapping) and str(h.get("Name", "")).lower() == "message-id":
                message_id = str(h.get("Value") or "").strip() or None
                break

    received_at = _parse_date_safe(payload.get("Date")) or datetime.now(timezone.utc)
    return (
        ParsedEmail(
            sender_email=sender_email,
            sender_name=sender_name,
            recipient_email=recipient_email,
            subject=subject[:512],
            raw_body=raw_body,
            external_message_id=message_id[:255] if message_id else None,
            received_at=received_at,
        ),
        "webhook_postmark",
    )


def parse_sendgrid_webhook(form: Mapping[str, Any]) -> tuple[ParsedEmail, str]:
    """Normalize a SendGrid Inbound Parse multipart/form-data payload into ParsedEmail."""
    raw_mime = form.get("email")
    if isinstance(raw_mime, str) and raw_mime.strip():
        parsed = parse_email_bytes(
            raw_mime.encode("utf-8", errors="replace"),
            filename="sendgrid_inbound.eml",
        )
        return parsed, "webhook_sendgrid"

    sender_name, sender_email = _extract_address(str(form.get("from") or ""))
    if not sender_email:
        raise ValidationError("SendGrid inbound payload missing valid 'from' address")

    _, recipient_email = _extract_address(str(form.get("to") or ""))
    subject = str(form.get("subject") or "(No Subject)").strip() or "(No Subject)"
    text_body = str(form.get("text") or "").strip()
    html_body = str(form.get("html") or "").strip()
    raw_body = _clean_text(text_body) if text_body else _strip_html(html_body)
    if not raw_body:
        raise ValidationError("SendGrid inbound payload has an empty email body")

    headers_raw = str(form.get("headers") or "")
    msg_id_match = _MESSAGE_ID_HEADER_RE.search(headers_raw)
    message_id = msg_id_match.group(1).strip() if msg_id_match else None

    return (
        ParsedEmail(
            sender_email=sender_email,
            sender_name=sender_name,
            recipient_email=recipient_email,
            subject=subject[:512],
            raw_body=raw_body,
            external_message_id=message_id[:255] if message_id else None,
            received_at=datetime.now(timezone.utc),
        ),
        "webhook_sendgrid",
    )


def parse_generic_webhook(payload: Mapping[str, Any]) -> tuple[ParsedEmail, str]:
    """Normalize a generic JSON inbound email payload into ParsedEmail."""
    if "FromFull" in payload or "TextBody" in payload or "MessageID" in payload:
        return parse_postmark_webhook(payload)

    raw_sender = str(payload.get("sender_email") or payload.get("from") or "").strip()
    parsed_name, parsed_email = _extract_address(raw_sender)
    sender_email = parsed_email or (raw_sender.lower() if "@" in raw_sender else "")
    if not sender_email:
        raise ValidationError("Inbound webhook JSON missing valid 'sender_email'")

    sender_name = str(payload.get("sender_name") or "").strip() or parsed_name
    raw_recipient = str(payload.get("recipient_email") or payload.get("to") or "").strip()
    _, recipient_email = _extract_address(raw_recipient)
    recipient_email = recipient_email or (raw_recipient.lower() if "@" in raw_recipient else None)

    subject = str(payload.get("subject") or "(No Subject)").strip() or "(No Subject)"
    text_body = str(payload.get("body") or payload.get("raw_body") or payload.get("text") or "").strip()
    html_body = str(payload.get("html_body") or payload.get("html") or "").strip()
    raw_body = _clean_text(text_body) if text_body else _strip_html(html_body)
    if not raw_body:
        raise ValidationError("Inbound webhook JSON has an empty email body")

    message_id = str(
        payload.get("external_message_id") or payload.get("message_id") or ""
    ).strip() or None
    received_at = _parse_date_safe(payload.get("received_at")) or datetime.now(timezone.utc)

    return (
        ParsedEmail(
            sender_email=sender_email,
            sender_name=sender_name,
            recipient_email=recipient_email,
            subject=subject[:512],
            raw_body=raw_body,
            external_message_id=message_id[:255] if message_id else None,
            received_at=received_at,
        ),
        "webhook_generic",
    )


async def resolve_webhook_organization(
    db: AsyncSession,
    *,
    workspace_slug: Optional[str] = None,
    recipient_email: Optional[str] = None,
) -> Organization:
    """Resolve target Organization from workspace slug, recipient email/sub-address, or default."""
    if workspace_slug and workspace_slug.strip():
        org = (
            await db.execute(
                select(Organization).where(Organization.slug == workspace_slug.strip().lower())
            )
        ).scalar_one_or_none()
        if org is not None:
            return org

    if recipient_email and recipient_email.strip():
        clean_rcpt = recipient_email.strip().lower()
        org = (
            await db.execute(
                select(Organization).where(Organization.inbound_email_address == clean_rcpt)
            )
        ).scalar_one_or_none()
        if org is not None:
            return org

        plus_match = _PLUS_ALIAS_RE.match(clean_rcpt)
        if plus_match:
            alias_slug = plus_match.group(1).lower()
            org = (
                await db.execute(select(Organization).where(Organization.slug == alias_slug))
            ).scalar_one_or_none()
            if org is not None:
                return org

    default_org = (
        await db.execute(select(Organization).where(Organization.is_default.is_(True)))
    ).scalar_one_or_none()
    if default_org is not None:
        return default_org

    from app.core.security import ensure_default_organization

    default_org = await ensure_default_organization(db)
    await db.flush()
    return default_org
