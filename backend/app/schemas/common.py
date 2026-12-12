"""Shared Pydantic base classes and auth/health/settings schemas."""

import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMBaseSchema(BaseModel):
    """Base schema configured for SQLAlchemy ORM attribute reading."""

    model_config = ConfigDict(from_attributes=True)


class UserRead(ORMBaseSchema):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(default="consultant", max_length=32)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserRead


class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: Optional[str] = None
    is_default: bool = False


class CollectionRead(ORMBaseSchema):
    id: uuid.UUID
    name: str
    description: Optional[str] = None
    owner_id: Optional[uuid.UUID] = None
    organization_id: Optional[uuid.UUID] = None
    is_default: bool
    created_at: datetime
    updated_at: datetime


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    slug: Optional[str] = Field(default=None, min_length=1, max_length=128)
    inbound_email_address: Optional[EmailStr] = None


class OrganizationUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    inbound_email_address: Optional[EmailStr] = None


class OrganizationRead(ORMBaseSchema):
    id: uuid.UUID
    name: str
    slug: str
    inbound_email_address: Optional[str] = None
    is_default: bool
    created_at: datetime
    updated_at: datetime


class ProviderHealthEntry(BaseModel):
    provider: str
    configured: bool
    model: str
    healthy: Optional[bool] = None
    latency_ms: Optional[int] = None
    error_category: Optional[str] = None
    message: Optional[str] = None


class ProviderSettingsResponse(BaseModel):
    gemini: ProviderHealthEntry
    groq: ProviderHealthEntry
    embedding_model: str
    embedding_dimension: int
    routing_table: dict[str, dict[str, Any]]


class HealthResponse(BaseModel):
    status: str
    environment: str
    version: str
    database: dict[str, Any]
    providers: dict[str, Any]
