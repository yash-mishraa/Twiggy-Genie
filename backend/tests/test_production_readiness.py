from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.agent.smoke import run_smoke_test
from app.core.config import Settings, settings
from app.core.logging import redact_sensitive
from app.core.security import SlidingWindowRateLimiter


def test_production_config_rejects_weak_secrets_and_localhost() -> None:
    # Default placeholder secret rejected in production
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            public_base_url="https://api.twiggy.example",
            mcp_issuer_url="https://api.twiggy.example",
            cors_origins=["https://twiggy.example"],
        )

    # Short secret rejected in production
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            auth_secret_key="too-short",
            public_base_url="https://api.twiggy.example",
            mcp_issuer_url="https://api.twiggy.example",
            cors_origins=["https://twiggy.example"],
        )

    # Localhost URL rejected in production
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            auth_secret_key="a" * 40,
            public_base_url="http://localhost:8000",
            mcp_issuer_url="https://api.twiggy.example",
            cors_origins=["https://twiggy.example"],
        )

    # Wildcard CORS rejected in production
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            auth_secret_key="a" * 40,
            public_base_url="https://api.twiggy.example",
            mcp_issuer_url="https://api.twiggy.example",
            cors_origins=["*"],
        )

    # Valid production config
    prod = Settings(
        environment="production",
        auth_secret_key="s" * 40,
        public_base_url="https://api.twiggy.example",
        mcp_issuer_url="https://api.twiggy.example",
        cors_origins=["https://twiggy.example"],
    )
    assert prod.is_production is True
    assert prod.dns_rebinding_protection_enabled is True
    assert prod.eval_endpoint_enabled is False


def test_readiness_endpoint_and_correlation_id(client: TestClient) -> None:
    r_ok = client.get("/ready", headers={"X-Correlation-ID": "corr-test-123"})
    assert r_ok.status_code == 200
    assert r_ok.json() == {"status": "ready", "database": "ok"}
    assert r_ok.headers["X-Correlation-ID"] == "corr-test-123"

    with patch("app.main.check_database_ready", return_value=False):
        r_down = client.get("/ready")
        assert r_down.status_code == 503
        assert r_down.json()["status"] == "not_ready"


def test_log_secret_redaction() -> None:
    raw = "Authorization: Bearer abc.def-123 sk-1234567890abcdef password=mysecret"
    redacted = redact_sensitive(raw)
    assert "abc.def-123" not in redacted
    assert "sk-1234567890abcdef" not in redacted
    assert "mysecret" not in redacted


def test_auth_rate_limit_and_eval_gate(client: TestClient) -> None:
    from app.api import routes_auth

    prev_limiter = routes_auth._auth_limiter
    routes_auth._auth_limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    try:
        for _ in range(2):
            r = client.post(
                "/api/auth/login", json={"email": "x@y.com", "password": "wrongpassword"}
            )
            assert r.status_code == 401
        r_limited = client.post(
            "/api/auth/login", json={"email": "x@y.com", "password": "wrongpassword"}
        )
        assert r_limited.status_code == 429
    finally:
        routes_auth._auth_limiter = prev_limiter

    prev_env = settings.environment
    prev_enable = settings.enable_eval_endpoint
    try:
        settings.environment = "production"
        settings.enable_eval_endpoint = None
        r_disabled = client.post(
            "/api/eval/token",
            json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
        )
        assert r_disabled.status_code == 403
    finally:
        settings.environment = prev_env
        settings.enable_eval_endpoint = prev_enable


@pytest.mark.anyio
async def test_smoke_test_fails_cleanly_without_api_key() -> None:
    prev_key = settings.llm_api_key
    settings.llm_api_key = ""
    try:
        code = await run_smoke_test()
        assert code == 1
    finally:
        settings.llm_api_key = prev_key
