import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.constants import (
    CITY_FALLBACK_COORDS,
    ORDER_STATUS_ACCEPTED,
    ORDER_STATUS_OUT_FOR_DELIVERY,
    ORDER_STATUS_PLACED,
    ORDER_STATUS_PREPARING,
)
from app.core.security import (
    generate_bearer_token,
    hash_bearer_token,
    hash_password,
    verify_password,
)
from app.models.order import Order
from app.models.user import Address, AuthToken, User, UserProfile
from app.schemas.auth import (
    AddressCreateRequest,
    AddressUpdateRequest,
    EvalTokenRequest,
    ProfileUpdateRequest,
    RegisterRequest,
)
from app.services.confirmation_service import invalidate_user_confirmations


def _issue_token(db: Session, user: User) -> str:
    raw_token = generate_bearer_token()
    expires_at = datetime.now(UTC) + timedelta(hours=settings.auth_token_ttl_hours)
    db.add(
        AuthToken(
            user_id=user.id,
            token_hash=hash_bearer_token(raw_token),
            expires_at=expires_at,
        )
    )
    return raw_token


def _create_fallback_address(db: Session, user: User, city: str) -> Address:
    lat, lng = CITY_FALLBACK_COORDS[city]
    addr = Address(
        user_id=user.id,
        label="City Center (Fallback)",
        address_line=f"{city} City Center (Default Evaluation Location)",
        city=city,
        latitude=lat,
        longitude=lng,
        is_default=True,
    )
    db.add(addr)
    return addr


def create_eval_user_and_token(db: Session, payload: EvalTokenRequest) -> str:
    """Create a fresh isolated user, profile, and fallback address, returning a bearer token."""
    user = User(is_active=True)
    db.add(user)
    db.flush()

    db.add(
        UserProfile(
            user_id=user.id,
            diet=payload.diet,
            allergens=payload.allergens,
            default_budget=payload.budget,
        )
    )
    _create_fallback_address(db, user, payload.city)
    raw_token = _issue_token(db, user)
    db.commit()
    return raw_token


def register_user(db: Session, payload: RegisterRequest) -> tuple[User, str]:
    """Register a standard email/password user and issue a bearer token."""
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email is already registered"
        )

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()

    db.add(
        UserProfile(
            user_id=user.id,
            diet=payload.diet,
            allergens=payload.allergens,
            default_budget=payload.default_budget,
        )
    )
    _create_fallback_address(db, user, payload.city)
    raw_token = _issue_token(db, user)
    db.commit()
    db.refresh(user)
    return user, raw_token


def login_user(db: Session, email: str, password: str) -> tuple[User, str]:
    """Authenticate an email/password user and issue a new bearer token."""
    user = db.scalar(select(User).where(User.email == email.lower()))
    if (
        user is None
        or user.password_hash is None
        or not verify_password(password, user.password_hash)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password"
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    raw_token = _issue_token(db, user)
    db.commit()
    return user, raw_token


def rotate_user_token(db: Session, user: User, current_raw_token: str) -> str:
    """Revoke the caller's current token and issue a fresh replacement."""
    now = datetime.now(UTC)
    db.execute(
        update(AuthToken)
        .where(AuthToken.token_hash == hash_bearer_token(current_raw_token))
        .values(revoked_at=now)
    )
    new_token = _issue_token(db, user)
    db.commit()
    return new_token


def revoke_bearer_token(db: Session, current_raw_token: str) -> None:
    """Revoke the caller's current bearer token on sign out."""
    now = datetime.now(UTC)
    db.execute(
        update(AuthToken)
        .where(
            AuthToken.token_hash == hash_bearer_token(current_raw_token),
            AuthToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    db.commit()


def authenticate_bearer_token(db: Session, raw_token: str) -> User:
    """Resolve and validate a bearer token, returning the active user with profile loaded."""
    token_hash = hash_bearer_token(raw_token)
    auth_token = db.scalar(
        select(AuthToken)
        .options(selectinload(AuthToken.user).selectinload(User.profile))
        .options(selectinload(AuthToken.user).selectinload(User.addresses))
        .where(AuthToken.token_hash == token_hash)
    )
    if auth_token is None or auth_token.revoked_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked bearer token"
        )
    if auth_token.expires_at <= datetime.now(UTC):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token has expired"
        )
    user = auth_token.user
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")
    if user.profile is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="User profile is missing"
        )
    return user


def update_profile(db: Session, user: User, payload: ProfileUpdateRequest) -> UserProfile:
    """Update authenticated user's profile constraints."""
    assert user.profile is not None
    if payload.diet is not None:
        user.profile.diet = payload.diet
    if payload.allergens is not None:
        user.profile.allergens = payload.allergens
    if payload.default_budget is not None:
        user.profile.default_budget = payload.default_budget
    invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(user.profile)
    return user.profile


def add_address(db: Session, user: User, payload: AddressCreateRequest) -> Address:
    """Add a delivery address for the authenticated user."""
    if payload.is_default:
        db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))
    fb_lat, fb_lon = CITY_FALLBACK_COORDS[payload.city]
    addr = Address(
        user_id=user.id,
        label=payload.label.strip(),
        address_line=payload.address_line.strip(),
        city=payload.city,
        latitude=payload.latitude if payload.latitude is not None else fb_lat,
        longitude=payload.longitude if payload.longitude is not None else fb_lon,
        is_default=payload.is_default,
    )
    db.add(addr)
    if payload.is_default:
        invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(addr)
    return addr


def update_user_address(
    db: Session, user: User, address_id: uuid.UUID, payload: AddressUpdateRequest
) -> Address:
    """Update an owned delivery address and maintain single-default consistency."""
    addr = db.scalar(select(Address).where(Address.id == address_id, Address.user_id == user.id))
    if addr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found")
    if payload.label is not None:
        addr.label = payload.label.strip()
    if payload.address_line is not None:
        addr.address_line = payload.address_line.strip()
    if payload.city is not None:
        addr.city = payload.city
        if payload.latitude is None and payload.longitude is None:
            fb_lat, fb_lon = CITY_FALLBACK_COORDS[payload.city]
            addr.latitude = fb_lat
            addr.longitude = fb_lon
    if payload.latitude is not None:
        addr.latitude = payload.latitude
    if payload.longitude is not None:
        addr.longitude = payload.longitude
    if payload.is_default is True:
        db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))
        addr.is_default = True
    elif payload.is_default is False:
        addr.is_default = False
    invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(addr)
    return addr


def set_default_address(db: Session, user: User, address_id: uuid.UUID) -> Address:
    """Mark one owned address as the user's default delivery address."""
    addr = db.scalar(select(Address).where(Address.id == address_id, Address.user_id == user.id))
    if addr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found")
    db.execute(update(Address).where(Address.user_id == user.id).values(is_default=False))
    addr.is_default = True
    invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(addr)
    return addr


def delete_user_address(db: Session, user: User, address_id: uuid.UUID) -> None:
    """Delete an owned address unless referenced by an active in-flight order."""
    addr = db.scalar(select(Address).where(Address.id == address_id, Address.user_id == user.id))
    if addr is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Address not found")
    active_statuses = {
        ORDER_STATUS_PLACED,
        ORDER_STATUS_ACCEPTED,
        ORDER_STATUS_PREPARING,
        ORDER_STATUS_OUT_FOR_DELIVERY,
    }
    in_use = db.scalar(
        select(Order.id).where(
            Order.user_id == user.id,
            Order.address_id == address_id,
            Order.status.in_(list(active_statuses)),
        )
    )
    if in_use is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete an address currently used by an active order",
        )
    was_default = addr.is_default
    db.delete(addr)
    db.flush()
    if was_default:
        replacement = db.scalar(select(Address).where(Address.user_id == user.id).limit(1))
        if replacement is not None:
            replacement.is_default = True
    invalidate_user_confirmations(db, user.id)
    db.commit()
