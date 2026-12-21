import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes_agent import router as agent_router
from app.api.routes_auth import router as auth_router
from app.api.routes_cart import router as cart_router
from app.api.routes_catalog import router as catalog_router
from app.api.routes_orders import router as orders_router
from app.core.config import settings
from app.core.logging import configure_logging, correlation_id_var
from app.db.session import check_database_ready
from app.mcp.server import mcp_server

configure_logging()
_http_logger = logging.getLogger("twiggy.http")
_mcp_app = mcp_server.streamable_http_app()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage the MCP Streamable HTTP session manager lifecycle."""
    async with mcp_server.session_manager.run():
        yield


app = FastAPI(
    title=settings.app_name,
    version="0.4.0",
    description="Twiggy Genie Commerce API, MCP Server, and AI Agent",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_and_timing_middleware(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
    """Attach correlation ID and log structured request duration without sensitive headers."""
    corr_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    token = correlation_id_var.set(corr_id)
    start = time.monotonic()
    try:
        response: Response = await call_next(request)
        duration_ms = round((time.monotonic() - start) * 1000.0, 2)
        response.headers["X-Correlation-ID"] = corr_id
        _http_logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            )
        )
        return response
    finally:
        correlation_id_var.reset(token)


app.include_router(auth_router)
app.include_router(agent_router)
app.include_router(catalog_router)
app.include_router(cart_router)
app.include_router(orders_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check confirming the application process is running."""
    return {"status": "ok", "service": "twiggy-genie-backend"}


@app.get("/ready")
def ready() -> JSONResponse:
    """Readiness check verifying PostgreSQL connectivity (independent of LLM availability)."""
    if not check_database_ready():
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "database": "unavailable"},
        )
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"status": "ready", "database": "ok"},
    )


app.mount("/", _mcp_app)
