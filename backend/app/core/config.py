from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_SECRET_PLACEHOLDER = "dev-insecure-change-me-in-production"


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "Twiggy Genie API"
    environment: Literal["development", "testing", "production"] = "development"
    database_url: str = "postgresql+psycopg://twiggy:twiggy@localhost:5432/twiggy_genie"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800

    cors_origins: list[str] = ["http://localhost:3000"]
    trusted_proxies: list[str] = []
    auth_secret_key: str = _DEV_SECRET_PLACEHOLDER
    auth_token_ttl_hours: int = 24 * 30
    auth_rate_limit_per_minute: int = 20
    eval_rate_limit_per_minute: int = 120
    chat_rate_limit_per_minute: int = 60
    enable_eval_endpoint: bool | None = None

    # Public URLs & MCP transport security
    public_base_url: str = "http://localhost:8000"
    mcp_issuer_url: str = "http://localhost:8000"
    mcp_resource_server_url: str | None = None
    mcp_allowed_hosts: list[str] = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    mcp_enable_dns_rebinding_protection: bool | None = None

    # OpenAI-compatible LLM configuration
    llm_api_key: str = ""
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "google/gemini-2.5-flash-lite"
    llm_timeout_seconds: float = 45.0

    # Optional Weather Context (disabled by default; fails open)
    weather_provider_enabled: bool = False
    weather_api_key: str = ""
    weather_base_url: str = "https://api.open-meteo.com/v1/forecast"
    weather_timeout_seconds: float = 2.0
    weather_cache_ttl_seconds: int = 900

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def dns_rebinding_protection_enabled(self) -> bool:
        if self.mcp_enable_dns_rebinding_protection is not None:
            return self.mcp_enable_dns_rebinding_protection
        return self.is_production

    @property
    def eval_endpoint_enabled(self) -> bool:
        if self.enable_eval_endpoint is not None:
            return self.enable_eval_endpoint
        return not self.is_production

    @model_validator(mode="after")
    def _normalize_database_url(self) -> "Settings":
        # Managed Postgres providers (Render, Railway, Neon, Heroku) often emit postgres:// or postgresql://.
        if self.database_url.startswith("postgres://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgres://") :]
        elif self.database_url.startswith("postgresql://"):
            self.database_url = "postgresql+psycopg://" + self.database_url[len("postgresql://") :]
        return self

    @model_validator(mode="after")
    def _validate_production_settings(self) -> "Settings":
        if self.environment != "production":
            return self

        if (
            not self.auth_secret_key
            or self.auth_secret_key == _DEV_SECRET_PLACEHOLDER
            or len(self.auth_secret_key) < 32
        ):
            raise ValueError(
                "Production requires a strong AUTH_SECRET_KEY (at least 32 characters, "
                "not the development placeholder)."
            )
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS cannot contain '*' in production.")
        for label, url in (
            ("PUBLIC_BASE_URL", self.public_base_url),
            ("MCP_ISSUER_URL", self.mcp_issuer_url),
        ):
            if "localhost" in url or "127.0.0.1" in url:
                raise ValueError(f"{label} must not point to localhost/127.0.0.1 in production.")
        if any("localhost" in origin or "127.0.0.1" in origin for origin in self.cors_origins):
            raise ValueError("CORS_ORIGINS must not contain localhost/127.0.0.1 in production.")
        return self


settings = Settings()
