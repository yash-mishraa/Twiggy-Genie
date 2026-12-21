import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import SUPPORTED_ALLERGENS, SUPPORTED_CITIES

DietType = Literal["veg", "nonveg", "jain", "eggetarian"]


def _validate_allergens(values: list[str]) -> list[str]:
    normalized = [v.strip().lower() for v in values]
    unknown = [v for v in normalized if v not in SUPPORTED_ALLERGENS]
    if unknown:
        raise ValueError(
            f"Unsupported allergen(s): {unknown}. Allowed: {sorted(SUPPORTED_ALLERGENS)}"
        )
    return list(dict.fromkeys(normalized))


def _validate_city(value: str) -> str:
    if value not in SUPPORTED_CITIES:
        raise ValueError(f"Unsupported city {value!r}. Allowed: {sorted(SUPPORTED_CITIES)}")
    return value


class EvalTokenRequest(BaseModel):
    """Payload for POST /api/eval/token."""

    diet: DietType
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: int | None = Field(default=None, ge=0, le=100_000)

    @field_validator("allergens")
    @classmethod
    def check_allergens(cls, v: list[str]) -> list[str]:
        return _validate_allergens(v)

    @field_validator("city")
    @classmethod
    def check_city(cls, v: str) -> str:
        return _validate_city(v)


class EvalTokenResponse(BaseModel):
    """Minimal response for POST /api/eval/token."""

    token: str


class RegisterRequest(BaseModel):
    """Standard user registration payload."""

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    default_budget: int | None = Field(default=None, ge=0, le=100_000)

    @field_validator("allergens")
    @classmethod
    def check_allergens(cls, v: list[str]) -> list[str]:
        return _validate_allergens(v)

    @field_validator("city")
    @classmethod
    def check_city(cls, v: str) -> str:
        return _validate_city(v)


class LoginRequest(BaseModel):
    """Email/password login payload."""

    email: str
    password: str


class AuthTokenResponse(BaseModel):
    """Token response for register/login/rotate."""

    token: str
    token_type: str = "bearer"
    user_id: uuid.UUID


class ProfileResponse(BaseModel):
    """User profile constraints."""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    diet: str
    allergens: list[str]
    default_budget: int | None


class ProfileUpdateRequest(BaseModel):
    """Partial update for authenticated user's profile."""

    diet: DietType | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=0, le=100_000)

    @field_validator("allergens")
    @classmethod
    def check_allergens(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else _validate_allergens(v)


class AddressCreateRequest(BaseModel):
    """Create a delivery address for the authenticated user."""

    label: str = Field(min_length=1, max_length=64)
    address_line: str = Field(min_length=1, max_length=255)
    city: str
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    is_default: bool = True

    @field_validator("city")
    @classmethod
    def check_city(cls, v: str) -> str:
        return _validate_city(v)


class AddressUpdateRequest(BaseModel):
    """Update an existing delivery address."""

    label: str | None = Field(default=None, min_length=1, max_length=64)
    address_line: str | None = Field(default=None, min_length=1, max_length=255)
    city: str | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    is_default: bool | None = None

    @field_validator("city")
    @classmethod
    def check_city(cls, v: str | None) -> str | None:
        return None if v is None else _validate_city(v)


class AddressResponse(BaseModel):
    """Serialized delivery address."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    address_line: str
    city: str
    latitude: float
    longitude: float
    is_default: bool


class PreferenceMemoryResponse(BaseModel):
    """Structured user preference memory."""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    cuisine_scores: dict[str, float]
    dish_scores: dict[str, float]
    restaurant_scores: dict[str, float]
    spice_scores: dict[str, float]
    veg_preference: str | None
    avg_spend: float | None
    order_count: int
    explicit_likes: list[str]
    explicit_dislikes: list[str]


class PreferenceUpdateRequest(BaseModel):
    """Update user-confirmed likes and dislikes."""

    explicit_likes: list[str] | None = None
    explicit_dislikes: list[str] | None = None
