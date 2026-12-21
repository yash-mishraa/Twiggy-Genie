from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "Twiggy Genie API"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://twiggy:twiggy@localhost:5432/twiggy_genie"
    cors_origins: list[str] = ["http://localhost:3000"]
    auth_secret_key: str = "dev-insecure-change-me-in-production"
    auth_token_ttl_hours: int = 24 * 30
    eval_rate_limit_per_minute: int = 120
    chat_rate_limit_per_minute: int = 60

    # Public URLs & MCP transport security
    public_base_url: str = "http://localhost:8000"
    mcp_issuer_url: str = "http://localhost:8000"
    mcp_resource_server_url: str | None = None
    mcp_allowed_hosts: list[str] = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
    mcp_enable_dns_rebinding_protection: bool | None = None

    # OpenAI-compatible LLM configuration
    llm_api_key: str = ""
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "google/gemini-2.0-flash-001"
    llm_timeout_seconds: float = 45.0

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def dns_rebinding_protection_enabled(self) -> bool:
        if self.mcp_enable_dns_rebinding_protection is not None:
            return self.mcp_enable_dns_rebinding_protection
        return self.is_production


settings = Settings()
