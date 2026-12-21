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

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
