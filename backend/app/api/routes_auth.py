from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_bearer_token, get_current_user
from app.core.config import settings
from app.core.security import SlidingWindowRateLimiter
from app.db.session import get_db
from app.models.user import Address, User
from app.schemas.auth import (
    AddressCreateRequest,
    AddressResponse,
    AuthTokenResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    RegisterRequest,
)
from app.services.auth_service import (
    add_address,
    create_eval_user_and_token,
    login_user,
    register_user,
    revoke_bearer_token,
    rotate_user_token,
    update_profile,
)

router = APIRouter(tags=["auth"])
_eval_limiter = SlidingWindowRateLimiter(max_requests=settings.eval_rate_limit_per_minute)
_auth_limiter = SlidingWindowRateLimiter(max_requests=settings.auth_rate_limit_per_minute)


def _enforce_auth_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    if not _auth_limiter.allow(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Authentication rate limit exceeded",
        )


@router.post(
    "/api/eval/token",
    response_model=EvalTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Create an isolated evaluation user and bearer token",
)
def issue_eval_token(
    payload: EvalTokenRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    """Provision a fresh evaluation user with the requested profile and return a bearer token."""
    if not settings.eval_endpoint_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Evaluation token endpoint is disabled in this environment",
        )
    client_ip = request.client.host if request.client else "unknown"
    if not _eval_limiter.allow(client_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Evaluation token rate limit exceeded",
        )
    token = create_eval_user_and_token(db, payload)
    return EvalTokenResponse(token=token)


@router.post(
    "/api/auth/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Register a standard user account with Argon2id password hashing."""
    _enforce_auth_rate_limit(request)
    user, token = register_user(db, payload)
    return AuthTokenResponse(token=token, user_id=user.id)


@router.post("/api/auth/login", response_model=AuthTokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Authenticate an email/password account and issue a bearer token."""
    _enforce_auth_rate_limit(request)
    user, token = login_user(db, payload.email, payload.password)
    return AuthTokenResponse(token=token, user_id=user.id)


@router.post("/api/auth/rotate", response_model=AuthTokenResponse)
def rotate(
    user: User = Depends(get_current_user),
    raw_token: str = Depends(get_current_bearer_token),
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    """Revoke the current bearer token and issue a fresh replacement."""
    new_token = rotate_user_token(db, user, raw_token)
    return AuthTokenResponse(token=new_token, user_id=user.id)


@router.post("/api/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    _user: User = Depends(get_current_user),
    raw_token: str = Depends(get_current_bearer_token),
    db: Session = Depends(get_db),
) -> None:
    """Revoke the current bearer token so it can no longer be used."""
    revoke_bearer_token(db, raw_token)


@router.get("/api/me/profile", response_model=ProfileResponse)
def get_profile(user: User = Depends(get_current_user)) -> ProfileResponse:
    """Return the authenticated user's authoritative dietary/allergen/budget profile."""
    assert user.profile is not None
    return ProfileResponse.model_validate(user.profile)


@router.patch("/api/me/profile", response_model=ProfileResponse)
def patch_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileResponse:
    """Update the authenticated user's profile constraints."""
    profile = update_profile(db, user, payload)
    return ProfileResponse.model_validate(profile)


@router.get("/api/me/addresses", response_model=list[AddressResponse])
def list_addresses(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AddressResponse]:
    """List delivery addresses owned by the authenticated user."""
    rows = db.scalars(select(Address).where(Address.user_id == user.id)).all()
    return [AddressResponse.model_validate(r) for r in rows]


@router.post(
    "/api/me/addresses",
    response_model=AddressResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_address(
    payload: AddressCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    """Add a delivery address for the authenticated user."""
    addr = add_address(db, user, payload)
    return AddressResponse.model_validate(addr)
