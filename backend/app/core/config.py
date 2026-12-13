"""Application configuration loaded from environment variables via pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

BACKEND_ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    """Typed settings matching .env.example environment variable names."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(BACKEND_ROOT / ".env")),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # --- App Metadata ---
    APP_NAME: str = "AI Tech Consultant API"
    APP_VERSION: str = "0.2.0"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"
    API_V1_PREFIX: str = "/api/v1"

    # --- Database (PostgreSQL + pgvector) ---
    POSTGRES_USER: str = "consultant"
    POSTGRES_PASSWORD: str = "consultant_dev_pass"
    POSTGRES_DB: str = "ai_tech_consultant"
    POSTGRES_HOST: str = "db"
    POSTGRES_PORT: int = 5432
    DATABASE_URL: str = (
        "postgresql+asyncpg://consultant:consultant_dev_pass@db:5432/ai_tech_consultant"
    )
    DATABASE_SYNC_URL: str = (
        "postgresql+psycopg://consultant:consultant_dev_pass@db:5432/ai_tech_consultant"
    )

    # --- AI Model Providers (Backend Only) ---
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    AI_REQUEST_TIMEOUT_SECONDS: float = 30.0
    AI_MAX_RETRIES: int = 2

    # --- Embeddings (local sentence-transformers OR gemini API for 512MB RAM tiers) ---
    EMBEDDING_PROVIDER: str = "local"
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSION: int = 384
    EMBEDDING_BATCH_SIZE: int = 32
    EMBEDDING_OFFLINE_DETERMINISTIC: bool = False

    # --- Security & Auth ---
    JWT_SECRET: str = "change-this-in-production-to-a-long-random-secret"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    CRAWL_API_TOKEN: str = "change-this-scheduled-crawl-bearer-token"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"
    MAX_UPLOAD_SIZE_MB: int = 25
    ENABLE_DEV_LOGIN: bool = True

    # --- Seeded Default Consultant ---
    DEFAULT_CONSULTANT_EMAIL: str = "consultant@aitech.dev"
    DEFAULT_CONSULTANT_PASSWORD: str = "consultant-dev-2026"
    DEFAULT_CONSULTANT_NAME: str = "Lead Tech Consultant"

    # --- Email Assistant Governance ---
    EMAIL_CONSECUTIVE_APPROVAL_THRESHOLD: int = 5
    INBOUND_EMAIL_WEBHOOK_SECRET: str = ""

    # --- Multi-Tenant Default Workspace ---
    DEFAULT_ORGANIZATION_NAME: str = "Default Workspace"
    DEFAULT_ORGANIZATION_SLUG: str = "default"

    # --- Storage ---
    STORAGE_DIR: str = Field(default=str(BACKEND_ROOT / "storage"))

    @model_validator(mode="after")
    def _sanitize_database_urls(self) -> "Settings":
        """Ensure special characters (like '@') in POSTGRES_PASSWORD never break SQLAlchemy URLs."""
        if not self.POSTGRES_PASSWORD:
            return self

        raw_async = self.DATABASE_URL or ""
        raw_sync = self.DATABASE_SYNC_URL or ""
        raw_token = f":{self.POSTGRES_PASSWORD}@"
        host_token = "@db:5432/"

        if raw_token in raw_async or not raw_async:
            host = "db" if host_token in raw_async else self.POSTGRES_HOST
            port = 5432 if host_token in raw_async else self.POSTGRES_PORT
            self.DATABASE_URL = URL.create(
                drivername="postgresql+asyncpg",
                username=self.POSTGRES_USER,
                password=self.POSTGRES_PASSWORD,
                host=host,
                port=port,
                database=self.POSTGRES_DB,
            ).render_as_string(hide_password=False)

        if raw_token in raw_sync or not raw_sync:
            host = "db" if host_token in raw_sync else self.POSTGRES_HOST
            port = 5432 if host_token in raw_sync else self.POSTGRES_PORT
            self.DATABASE_SYNC_URL = URL.create(
                drivername="postgresql+psycopg",
                username=self.POSTGRES_USER,
                password=self.POSTGRES_PASSWORD,
                host=host,
                port=port,
                database=self.POSTGRES_DB,
            ).render_as_string(hide_password=False)

        return self

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse comma-separated CORS_ORIGINS into a cleaned list without trailing slashes."""
        return [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]

    @property
    def max_upload_size_bytes(self) -> int:
        """Maximum allowed upload size in bytes."""
        return max(1, self.MAX_UPLOAD_SIZE_MB) * 1024 * 1024

    @property
    def is_gemini_configured(self) -> bool:
        """Return True when a non-empty Gemini API key is configured."""
        return bool(self.GEMINI_API_KEY and self.GEMINI_API_KEY.strip())

    @property
    def is_groq_configured(self) -> bool:
        """Return True when a non-empty Groq API key is configured."""
        return bool(self.GROQ_API_KEY and self.GROQ_API_KEY.strip())

    @property
    def storage_path(self) -> Path:
        """Return resolved Path for local artifact/upload storage."""
        return Path(self.STORAGE_DIR).resolve()


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
