"""
Centralized application settings loaded from environment variables.

Uses Pydantic Settings v2 so configuration is validated at startup.
Secrets are stored using SecretStr or excluded from string representations
to ensure API keys are never accidentally logged.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application environment
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_name: str = "Talent Market Scout"
    api_v1_prefix: str = "/api/v1"
    frontend_url: str = "http://localhost:5173"

    # Security / JWT
    jwt_secret_key: SecretStr = Field(
        default=SecretStr("dev-only-insecure-secret-change-in-production"),
        description="Secret key used to sign JWT access tokens.",
    )
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60 * 24  # 24 hours

    # Primary LLM provider (Gemini)
    primary_llm_provider: Literal["gemini", "groq"] = "gemini"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-2.5-flash"

    # Secondary/fallback LLM provider (Groq)
    fallback_llm_provider: Literal["gemini", "groq"] = "groq"
    groq_api_key: SecretStr | None = None
    groq_model: str = "llama-3.3-70b-versatile"

    # Jobs data provider (Primary: Adzuna)
    adzuna_app_id: str | None = None
    adzuna_app_key: SecretStr | None = None
    adzuna_results_per_page: int = Field(default=50, ge=1, le=50)
    adzuna_max_pages_per_search: int = Field(default=1, ge=1, le=5)

    # Optional fallback jobs provider (JSearch via RapidAPI)
    jsearch_api_key: SecretStr | None = None
    jsearch_api_host: str = "jsearch.p.rapidapi.com"

    # Agent & analysis tuning
    minimum_posting_threshold: int = Field(default=5, ge=1, le=100)
    large_dataset_threshold: int = Field(default=200, ge=10, le=5000)
    max_parallel_analysis_workers: int = Field(default=4, ge=1, le=16)
    pdf_export_dir: str = "exports"

    # PostgreSQL connections
    # DATABASE_URL: pooled connection for SQLAlchemy application tables
    database_url: str = ""
    # CHECKPOINT_DATABASE_URL: direct (non-pooled) connection for LangGraph checkpoints
    checkpoint_database_url: str = ""

    # Optional LangSmith observability
    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "talent-market-scout"
    langsmith_endpoint: str = "https://api.smith.langchain.com"
    langsmith_agent_id: str = "talent-market-scout"
    langsmith_agent_environment: str = "development"

    @field_validator(
        "gemini_api_key",
        "groq_api_key",
        "adzuna_app_key",
        "jsearch_api_key",
        "langsmith_api_key",
        mode="before",
    )
    @classmethod
    def _empty_string_to_none(cls, value: str | SecretStr | None) -> str | SecretStr | None:
        """Treat empty environment variable strings as unset (None)."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    def get_sqlalchemy_database_url(self) -> str:
        """
        Return a SQLAlchemy-compatible database URL.

        Normalizes `postgres://` or `postgresql://` to `postgresql+psycopg://`
        when psycopg 3 is used, while leaving SQLite URLs untouched for tests.
        """
        url = self.database_url.strip()
        if not url:
            return ""
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url

    def is_provider_configured(self, provider: str) -> bool:
        """Return True if the requested LLM provider has a non-empty API key."""
        normalized = provider.strip().lower()
        if normalized == "gemini":
            return self.gemini_api_key is not None and bool(self.gemini_api_key.get_secret_value().strip())
        if normalized == "groq":
            return self.groq_api_key is not None and bool(self.groq_api_key.get_secret_value().strip())
        return False


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so env vars are parsed once."""
    return Settings()
