import uuid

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
    AddressUpdateRequest,
    AuthTokenResponse,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    PreferenceMemoryResponse,
    PreferenceUpdateRequest,
    ProfileResponse,
    ProfileUpdateRequest,
    RegisterRequest,
)
from app.services.auth_service import (
    add_address,
    create_eval_user_and_token,
    delete_user_address,
    login_user,
    register_user,
    revoke_bearer_token,
    rotate_user_token,
    set_default_address,
    update_profile,
    update_user_address,
)
from app.services.preference_service import (
    clear_preference_memory,
    get_or_create_preference_memory,
    update_explicit_preferences,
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


@router.put("/api/me/addresses/{address_id}", response_model=AddressResponse)
def edit_address(
    address_id: uuid.UUID,
    payload: AddressUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    """Update an owned delivery address."""
    return AddressResponse.model_validate(update_user_address(db, user, address_id, payload))


@router.post("/api/me/addresses/{address_id}/default", response_model=AddressResponse)
def make_default_address(
    address_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AddressResponse:
    """Select an owned address as the default delivery address."""
    return AddressResponse.model_validate(set_default_address(db, user, address_id))


@router.delete("/api/me/addresses/{address_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_address(
    address_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete an owned delivery address."""
    delete_user_address(db, user, address_id)


@router.get("/api/me/preferences", response_model=PreferenceMemoryResponse)
def get_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreferenceMemoryResponse:
    """Inspect the authenticated user's preference memory."""
    mem = get_or_create_preference_memory(db, user)
    db.commit()
    return PreferenceMemoryResponse.model_validate(mem)


@router.patch("/api/me/preferences", response_model=PreferenceMemoryResponse)
def patch_preferences(
    payload: PreferenceUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreferenceMemoryResponse:
    """Update user-confirmed likes and dislikes."""
    mem = update_explicit_preferences(
        db,
        user,
        explicit_likes=payload.explicit_likes,
        explicit_dislikes=payload.explicit_dislikes,
    )
    return PreferenceMemoryResponse.model_validate(mem)


@router.delete("/api/me/preferences", response_model=PreferenceMemoryResponse)
def delete_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PreferenceMemoryResponse:
    """Clear all learned and explicit preference memory for the authenticated user."""
    mem = clear_preference_memory(db, user)
    return PreferenceMemoryResponse.model_validate(mem)
