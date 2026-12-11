"""Security utilities: JWT auth, password hashing, SSRF guard, upload validation, prompt delimiters."""

import hmac
import ipaddress
import re
import socket
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional
from urllib.parse import urlparse

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.errors import AuthenticationError, AuthorizationError, SSRFBlockedError, ValidationError

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)

ALLOWED_UPLOAD_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".docx", ".txt", ".md", ".csv", ".eml", ".png", ".jpg", ".jpeg", ".webp"}
)

_BLOCKED_HOSTNAMES: frozenset[str] = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata",
    }
)

_BLOCKED_HOST_SUFFIXES: tuple[str, ...] = (".localhost", ".local", ".internal", ".arpa")

_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_PROMPT_TAG_RE = re.compile(r"</?untrusted_data[^>]*>", re.IGNORECASE)


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password with bcrypt."""
    return pwd_context.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not hashed_password:
        return False
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(
    subject: str,
    *,
    extra_claims: Optional[dict[str, Any]] = None,
    expires_minutes: Optional[int] = None,
) -> str:
    """Create a signed JWT access token."""
    now = datetime.now(timezone.utc)
    expire_delta = timedelta(minutes=expires_minutes or settings.JWT_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + expire_delta).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid access token") from exc

    if not payload.get("sub"):
        raise AuthenticationError("Token missing subject claim")
    return payload


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    """FastAPI dependency returning the authenticated active User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Bearer authentication token required")

    payload = decode_access_token(credentials.credentials)
    user_id_raw = str(payload["sub"])
    try:
        user_uuid = uuid.UUID(user_id_raw)
    except ValueError as exc:
        raise AuthenticationError("Invalid user identifier in token") from exc

    from app.models.user import User

    result = await db.execute(select(User).where(User.id == user_uuid))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise AuthenticationError("User not found or inactive")
    return user


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    """FastAPI dependency returning authenticated User if Bearer token is provided, else None."""
    if credentials is None:
        return None
    return await get_current_user(credentials=credentials, db=db)


def require_roles(*allowed_roles: str):
    """Dependency factory enforcing that the authenticated user has one of allowed_roles."""

    async def _role_checker(user=Depends(get_current_user)):
        if user.role not in allowed_roles:
            raise AuthorizationError(
                f"Role '{user.role}' is not permitted for this operation"
            )
        return user

    return _role_checker


def verify_crawl_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> str:
    """Validate the scheduled crawl Bearer token using constant-time comparison."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Crawl API Bearer token required")
    expected = settings.CRAWL_API_TOKEN
    if not expected or not hmac.compare_digest(credentials.credentials, expected):
        raise AuthenticationError("Invalid crawl API token")
    return credentials.credentials


async def ensure_default_consultant(db: AsyncSession):
    """Idempotently seed the default consultant user and default collection."""
    from app.models.collection import Collection
    from app.models.user import User

    stmt = select(User).where(User.email == settings.DEFAULT_CONSULTANT_EMAIL)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        user = User(
            email=settings.DEFAULT_CONSULTANT_EMAIL,
            full_name=settings.DEFAULT_CONSULTANT_NAME,
            hashed_password=hash_password(settings.DEFAULT_CONSULTANT_PASSWORD),
            role="admin",
            is_active=True,
        )
        db.add(user)
        await db.flush()

    coll_stmt = select(Collection).where(Collection.is_default.is_(True))
    coll_result = await db.execute(coll_stmt)
    default_collection = coll_result.scalar_one_or_none()
    if default_collection is None:
        default_collection = Collection(
            name="Default Knowledge Base",
            description="Primary consulting knowledge repository",
            owner_id=user.id,
            is_default=True,
        )
        db.add(default_collection)

    await db.commit()
    await db.refresh(user)
    return user


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if an IP address is private, loopback, link-local, multicast, or reserved."""
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        if _is_disallowed_ip(ip_obj.ipv4_mapped):
            return True
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


def validate_external_url(url: str, *, resolve_dns: bool = True) -> str:
    """Validate an external HTTP(S) URL against SSRF rules.

    Blocks non-http(s) schemes, localhost/internal hostnames, private/loopback/link-local
    IP literals, and hostnames whose DNS records resolve to disallowed IP ranges.
    """
    if not url or not isinstance(url, str):
        raise SSRFBlockedError("URL must be a non-empty string")

    cleaned = url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme.lower() not in {"http", "https"}:
        raise SSRFBlockedError(
            f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are allowed."
        )

    if not parsed.netloc or not parsed.hostname:
        raise SSRFBlockedError("URL must include a valid hostname")

    if parsed.username or parsed.password:
        raise SSRFBlockedError("URLs containing embedded credentials are not permitted")

    hostname = parsed.hostname.strip().lower().rstrip(".")
    if hostname in _BLOCKED_HOSTNAMES or any(
        hostname.endswith(suffix) for suffix in _BLOCKED_HOST_SUFFIXES
    ):
        raise SSRFBlockedError(f"Blocked internal or loopback hostname: '{hostname}'")

    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_disallowed_ip(ip_literal):
            raise SSRFBlockedError(f"Blocked non-public IP address: '{hostname}'")
        return cleaned

    if resolve_dns:
        port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
        try:
            addr_info = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise SSRFBlockedError(
                f"Unable to resolve hostname '{hostname}' for SSRF verification"
            ) from exc

        if not addr_info:
            raise SSRFBlockedError(f"No DNS records found for '{hostname}'")

        for entry in addr_info:
            sockaddr = entry[4]
            resolved_ip_raw = sockaddr[0].split("%", 1)[0]
            resolved_ip = ipaddress.ip_address(resolved_ip_raw)
            if _is_disallowed_ip(resolved_ip):
                raise SSRFBlockedError(
                    f"Hostname '{hostname}' resolves to blocked non-public IP '{resolved_ip}'"
                )

    return cleaned


def sanitize_filename(filename: str) -> str:
    """Strip directory traversal components and unsafe characters from an upload filename."""
    base = Path(filename.replace("\\", "/")).name.strip()
    sanitized = _FILENAME_SAFE_RE.sub("_", base).strip(".")
    if not sanitized:
        raise ValidationError("Invalid filename")
    return sanitized


def validate_upload_file(
    filename: str,
    size_bytes: int,
    *,
    allowed_extensions: Optional[Iterable[str]] = None,
    max_size_bytes: Optional[int] = None,
) -> str:
    """Validate uploaded file extension and size; return sanitized filename."""
    if not filename or not filename.strip():
        raise ValidationError("Uploaded file must have a non-empty filename")

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    allowed = frozenset(allowed_extensions or ALLOWED_UPLOAD_EXTENSIONS)

    if ext not in allowed:
        raise ValidationError(
            f"File extension '{ext or 'none'}' is not allowed",
            details={"allowed_extensions": sorted(allowed)},
        )

    if size_bytes <= 0:
        raise ValidationError("Uploaded file must not be empty")

    limit = max_size_bytes if max_size_bytes is not None else settings.max_upload_size_bytes
    if size_bytes > limit:
        raise ValidationError(
            f"Uploaded file exceeds maximum allowed size of {limit} bytes",
            details={"size_bytes": size_bytes, "max_size_bytes": limit},
        )

    return safe_name


def sanitize_prompt_input(text: str) -> str:
    """Neutralize untrusted delimiter tags inside raw text before prompt wrapping."""
    if not text:
        return ""
    cleaned = text.replace("\x00", "")
    return _PROMPT_TAG_RE.sub("[filtered-tag]", cleaned)


def wrap_untrusted_content(
    source_label: str,
    content: str,
    *,
    source_id: Optional[str] = None,
) -> str:
    """Wrap untrusted external content in explicit prompt-injection boundary delimiters."""
    safe_label = re.sub(r"[^A-Za-z0-9_.:-]", "_", source_label)
    safe_body = sanitize_prompt_input(content)
    id_attr = f' source_id="{re.sub(r"[^A-Za-z0-9_-]", "", source_id)}"' if source_id else ""
    return (
        f'<untrusted_data source="{safe_label}"{id_attr}>\n'
        f"{safe_body}\n"
        f"</untrusted_data>"
    )
