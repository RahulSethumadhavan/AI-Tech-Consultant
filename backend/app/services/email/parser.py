"""Email parser for manual JSON payloads and uploaded .eml / .txt email files."""

import email
import html
import re
from datetime import datetime, timezone
from email import policy
from email.message import EmailMessage
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel

from app.core.errors import ValidationError
from app.core.security import validate_upload_file
from app.schemas.workflows import EmailCreate

ALLOWED_EMAIL_EXTENSIONS: frozenset[str] = frozenset({".eml", ".txt"})

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_LINE_RE = re.compile(r"\n{3,}")
_SIMPLE_HEADER_RE = re.compile(r"^(From|To|Subject|Message-ID|Date):\s*(.+)$", re.IGNORECASE)


class ParsedEmail(BaseModel):
    """Normalized inbound email payload ready for DB storage and triage."""

    sender_email: str
    sender_name: Optional[str] = None
    recipient_email: Optional[str] = None
    subject: str
    raw_body: str
    external_message_id: Optional[str] = None
    received_at: Optional[datetime] = None


def _clean_text(text: str) -> str:
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    cleaned = _WHITESPACE_LINE_RE.sub("\n\n", cleaned)
    return cleaned.strip()


def _strip_html(raw_html: str) -> str:
    no_scripts = re.sub(
        r"<(script|style)[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL
    )
    text = _HTML_TAG_RE.sub(" ", no_scripts)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    return _clean_text("\n".join(line for line in lines if line))


def _decode_bytes(raw_bytes: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _extract_address(raw_header: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if not raw_header:
        return None, None
    name, addr = parseaddr(raw_header.strip())
    cleaned_name = name.strip() or None
    cleaned_addr = addr.strip().lower() or None
    if cleaned_addr and not _EMAIL_RE.match(cleaned_addr):
        cleaned_addr = None
    return cleaned_name, cleaned_addr


def _extract_body_from_email_message(msg: EmailMessage) -> str:
    plain_parts: list[str] = []
    html_parts: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            disposition = (part.get_content_disposition() or "").lower()
            if disposition == "attachment":
                continue
            content_type = part.get_content_type().lower()
            if content_type == "text/plain":
                try:
                    content = part.get_content()
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    content = _decode_bytes(payload)
                if isinstance(content, str) and content.strip():
                    plain_parts.append(content)
            elif content_type == "text/html":
                try:
                    content = part.get_content()
                except Exception:
                    payload = part.get_payload(decode=True) or b""
                    content = _decode_bytes(payload)
                if isinstance(content, str) and content.strip():
                    html_parts.append(_strip_html(content))
    else:
        content_type = msg.get_content_type().lower()
        try:
            content = msg.get_content()
        except Exception:
            payload = msg.get_payload(decode=True) or b""
            content = _decode_bytes(payload)
        if isinstance(content, str):
            if content_type == "text/html":
                html_parts.append(_strip_html(content))
            else:
                plain_parts.append(content)

    if plain_parts:
        return _clean_text("\n\n".join(plain_parts))
    if html_parts:
        return _clean_text("\n\n".join(html_parts))
    return ""


def _parse_date_header(raw_date: Optional[str]) -> Optional[datetime]:
    if not raw_date:
        return None
    try:
        dt = parsedate_to_datetime(raw_date.strip())
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt
    except (TypeError, ValueError, IndexError):
        return None


def _parse_plain_txt_headers(text: str) -> tuple[dict[str, str], str]:
    headers: dict[str, str] = {}
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    body_start = 0

    for idx, line in enumerate(lines):
        if not line.strip():
            body_start = idx + 1
            break
        match = _SIMPLE_HEADER_RE.match(line.strip())
        if not match:
            if idx == 0:
                return {}, text
            body_start = idx
            break
        headers[match.group(1).lower()] = match.group(2).strip()
        body_start = idx + 1

    body = "\n".join(lines[body_start:]).strip()
    if not body and headers:
        body = ""
    return headers, body


def parse_manual_email(payload: EmailCreate | dict[str, Any]) -> ParsedEmail:
    """Validate and normalize a manual JSON email intake payload."""
    data = payload if isinstance(payload, EmailCreate) else EmailCreate.model_validate(payload)
    subject = _clean_text(data.subject)
    raw_body = _clean_text(data.raw_body)
    if not subject:
        raise ValidationError("Email subject must not be empty")
    if not raw_body:
        raise ValidationError("Email body must not be empty")

    return ParsedEmail(
        sender_email=str(data.sender_email).strip().lower(),
        sender_name=data.sender_name.strip() if data.sender_name else None,
        recipient_email=str(data.recipient_email).strip().lower() if data.recipient_email else None,
        subject=subject[:512],
        raw_body=raw_body,
        external_message_id=data.external_message_id.strip() if data.external_message_id else None,
        received_at=datetime.now(timezone.utc),
    )


def parse_email_bytes(
    raw_bytes: bytes,
    *,
    filename: str = "email.eml",
    sender_email_override: Optional[str] = None,
    sender_name_override: Optional[str] = None,
    recipient_email_override: Optional[str] = None,
    subject_override: Optional[str] = None,
) -> ParsedEmail:
    """Parse an uploaded .eml or .txt email file into a normalized ParsedEmail."""
    safe_name = validate_upload_file(
        filename,
        len(raw_bytes),
        allowed_extensions=ALLOWED_EMAIL_EXTENSIONS,
    )
    ext = Path(safe_name).suffix.lower()

    sender_name: Optional[str] = None
    sender_email: Optional[str] = None
    recipient_email: Optional[str] = None
    subject: Optional[str] = None
    external_message_id: Optional[str] = None
    received_at: Optional[datetime] = None
    raw_body = ""

    if ext == ".eml":
        msg = email.parser.BytesParser(policy=policy.default).parsebytes(raw_bytes)
        sender_name, sender_email = _extract_address(msg.get("From"))
        _, recipient_email = _extract_address(msg.get("To"))
        raw_subject = msg.get("Subject")
        subject = _clean_text(str(raw_subject)) if raw_subject else None
        raw_msg_id = msg.get("Message-ID")
        external_message_id = str(raw_msg_id).strip() if raw_msg_id else None
        received_at = _parse_date_header(msg.get("Date"))
        raw_body = _extract_body_from_email_message(msg)
    else:
        decoded = _decode_bytes(raw_bytes)
        headers, body_text = _parse_plain_txt_headers(decoded)
        if headers:
            sender_name, sender_email = _extract_address(headers.get("from"))
            _, recipient_email = _extract_address(headers.get("to"))
            subject = _clean_text(headers["subject"]) if headers.get("subject") else None
            external_message_id = headers.get("message-id")
            received_at = _parse_date_header(headers.get("date"))
            raw_body = _clean_text(body_text)
        else:
            raw_body = _clean_text(decoded)

    if sender_email_override:
        override_name, override_addr = _extract_address(sender_email_override)
        sender_email = override_addr or sender_email_override.strip().lower()
        if override_name and not sender_name_override:
            sender_name = override_name
    if sender_name_override:
        sender_name = sender_name_override.strip() or sender_name
    if recipient_email_override:
        _, rec_addr = _extract_address(recipient_email_override)
        recipient_email = rec_addr or recipient_email_override.strip().lower()
    if subject_override:
        subject = _clean_text(subject_override)

    if not sender_email or not _EMAIL_RE.match(sender_email):
        raise ValidationError(
            "Unable to extract a valid sender email address from uploaded file",
            details={"filename": safe_name},
        )

    if not subject:
        subject = Path(safe_name).stem.replace("_", " ").strip() or "Client Email Inquiry"

    if not raw_body:
        raise ValidationError(
            "Uploaded email file does not contain a readable message body",
            details={"filename": safe_name},
        )

    return ParsedEmail(
        sender_email=sender_email,
        sender_name=sender_name,
        recipient_email=recipient_email,
        subject=subject[:512],
        raw_body=raw_body,
        external_message_id=external_message_id[:255] if external_message_id else None,
        received_at=received_at or datetime.now(timezone.utc),
    )
