from collections.abc import Callable
from contextlib import AbstractContextManager

from fastapi import HTTPException
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.user import User
from app.services.auth_service import authenticate_bearer_token

# Overridable session factory for isolated test databases.
_session_factory: Callable[[], AbstractContextManager[Session]] = SessionLocal


def set_mcp_session_factory(
    factory: Callable[[], AbstractContextManager[Session]],
) -> None:
    """Override the SQLAlchemy session factory used by MCP request handlers."""
    global _session_factory
    _session_factory = factory


def get_mcp_session() -> AbstractContextManager[Session]:
    """Open a request-scoped database session for MCP authentication and tool calls."""
    return _session_factory()


class TwiggyTokenVerifier(TokenVerifier):
    """Verify opaque Twiggy bearer tokens against the database on every MCP request."""

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            with get_mcp_session() as db:
                user = authenticate_bearer_token(db, token)
                return AccessToken(
                    token=token,
                    client_id=str(user.id),
                    scopes=["mcp"],
                    subject=str(user.id),
                )
        except HTTPException:
            return None


def resolve_mcp_user(db: Session) -> User:
    """Resolve and re-verify the authenticated User from the current MCP request context."""
    access_token = get_access_token()
    if access_token is None:
        raise HTTPException(status_code=401, detail="AUTHENTICATION_REQUIRED")
    return authenticate_bearer_token(db, access_token.token)
