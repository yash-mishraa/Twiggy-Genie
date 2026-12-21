from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_auth import router as auth_router
from app.api.routes_cart import router as cart_router
from app.api.routes_catalog import router as catalog_router
from app.api.routes_orders import router as orders_router
from app.core.config import settings

app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="Twiggy Genie Commerce API (Database, Auth, Catalog, Guardrails, Cart, Orders)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(catalog_router)
app.include_router(cart_router)
app.include_router(orders_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check for the backend service."""
    return {"status": "ok", "service": "twiggy-genie-backend"}
