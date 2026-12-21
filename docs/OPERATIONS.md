# Twiggy Genie Operations Guide

## 1. Environment Separation & Fail-Fast Rules

`ENVIRONMENT` must be one of `development`, `testing`, or `production`.

When `ENVIRONMENT=production`, `Settings` enforces at startup:
- `AUTH_SECRET_KEY` must be at least 32 characters and not the development placeholder.
- `PUBLIC_BASE_URL` and `MCP_ISSUER_URL` must not contain `localhost` or `127.0.0.1`.
- `CORS_ORIGINS` must not contain `*`, `localhost`, or `127.0.0.1`.
- `MCP_ENABLE_DNS_REBINDING_PROTECTION` defaults to `true`.
- `ENABLE_EVAL_ENDPOINT` defaults to `false` (`POST /api/eval/token` returns `403` unless explicitly enabled).

### Browser-Facing vs. Internal URLs
- **Local dev**: Leave `NEXT_PUBLIC_API_URL` unset; `frontend/next.config.ts` proxies `/api/*` to `BACKEND_INTERNAL_URL` (`http://127.0.0.1:8000`).
- **Production**: Set `NEXT_PUBLIC_API_URL` at frontend build/runtime to the public backend HTTPS origin (`https://api.example.com`) and configure `CORS_ORIGINS` on the backend to match the frontend origin.

## 2. Database Pooling, Migrations & Backup/Restore

SQLAlchemy `create_engine` uses `pool_pre_ping=True`, `DB_POOL_SIZE` (default `10`), `DB_MAX_OVERFLOW` (default `20`), `DB_POOL_TIMEOUT` (`30s`), and `DB_POOL_RECYCLE` (`1800s`).

### Migrations
```bash
cd backend
uv run alembic current
uv run alembic upgrade head
```

Rollback one revision if needed (never reset production databases):
```bash
cd backend && uv run alembic downgrade -1
```

### Backup & Restore
```bash
# Backup
pg_dump "$DATABASE_URL" --format=custom --file=twiggy_backup.dump

# Restore into target database
pg_restore --clean --if-exists --dbname="$DATABASE_URL" twiggy_backup.dump
```

## 3. Health, Readiness & Observability

- **Liveness**: `GET /health` → `200 {"status": "ok", "service": "twiggy-genie-backend"}`
- **Readiness**: `GET /ready` → `200 {"status": "ready", "database": "ok"}` or `503 {"status": "not_ready", "database": "unavailable"}` (independent of LLM provider availability).
- **Structured Logging**: JSON logs (`timestamp`, `level`, `logger`, `correlation_id`, `message`) with `X-Correlation-ID` propagation and automatic redaction of `Bearer` tokens, `sk-`/`AIza` keys, and `password`/`secret` values.

## 4. LLM Provider Smoke Test

Verify live provider connectivity without placing orders or mutating user data:
```bash
cd backend && uv run python -m app.agent.smoke
```

## 5. Production Docker Builds

```bash
docker build -f backend/Dockerfile -t twiggy-genie-backend:prod .
docker build --build-arg NEXT_PUBLIC_API_URL=https://api.example.com -t twiggy-genie-frontend:prod ./frontend
```

Both images use multi-stage builds, non-root runtime users (`appuser`, `nextjs`), and `HEALTHCHECK` probes. See `docker-compose.prod.yml` for full-stack production composition.

## 6. Rate Limiting & Operational Limitations

- Auth (`AUTH_RATE_LIMIT_PER_MINUTE=20`), eval (`EVAL_RATE_LIMIT_PER_MINUTE=120`), and chat (`CHAT_RATE_LIMIT_PER_MINUTE=60`) use an in-memory per-process `SlidingWindowRateLimiter`.
- **Multi-worker / multi-instance constraint**: Because rate limits and `FastMCP` Streamable HTTP session state are process-local, run a single backend worker per instance or place rate limiting / sticky sessions at the reverse proxy (e.g. Cloudflare, Nginx, ALB) when scaling horizontally.
- Order status progression uses `simulate_due_orders` (deterministic simulator) rather than a live courier integration.

## 7. Pre-Deployment Checklist

1. Set `ENVIRONMENT=production` and a 32+ character random `AUTH_SECRET_KEY`.
2. Configure managed PostgreSQL `DATABASE_URL` and run `alembic upgrade head` + `seed_db.py`.
3. Set `PUBLIC_BASE_URL`, `MCP_ISSUER_URL`, `MCP_ALLOWED_HOSTS`, and `CORS_ORIGINS` to production domains.
4. Set `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` and verify `python -m app.agent.smoke`.
5. Keep `ENABLE_EVAL_ENDPOINT` unset (`false`) unless running automated hackathon evaluation.
6. Configure `/health` (liveness) and `/ready` (readiness) probes in your container platform.
