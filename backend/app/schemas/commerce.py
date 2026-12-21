import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RestaurantOut(BaseModel):
    """Serialized restaurant catalog item."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    description: str
    latitude: float
    longitude: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class DishOut(BaseModel):
    """Serialized dish catalog item."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class DishSearchItemOut(BaseModel):
    """Dish search result enriched with restaurant availability and optional ETA."""

    dish: DishOut
    restaurant_name: str
    city: str
    cuisine: str
    restaurant_rating: float
    is_open: bool
    estimated_eta_minutes: int | None = None


class PaginatedRestaurants(BaseModel):
    """Paginated list of restaurants."""

    total: int
    limit: int
    offset: int
    items: list[RestaurantOut]


class PaginatedDishes(BaseModel):
    """Paginated list of dishes."""

    total: int
    limit: int
    offset: int
    items: list[DishOut]


class PaginatedDishSearch(BaseModel):
    """Paginated search results across dishes and restaurants."""

    total: int
    limit: int
    offset: int
    items: list[DishSearchItemOut]


class CartAddItemRequest(BaseModel):
    """Add a dish to the authenticated user's cart."""

    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)
    replace_cart: bool = False


class CartUpdateItemRequest(BaseModel):
    """Update quantity of an existing cart item."""

    quantity: int = Field(ge=1, le=50)


class CartItemOut(BaseModel):
    """Serialized cart item with server-derived pricing."""

    id: uuid.UUID
    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int


class CartOut(BaseModel):
    """Serialized user cart with totals and ETA."""

    id: uuid.UUID
    restaurant_id: str | None
    restaurant_name: str | None
    items: list[CartItemOut]
    total_amount: int
    eta_minutes: int | None
    requires_high_value_confirmation: bool


class OrderPreviewRequest(BaseModel):
    """Request to preview the current cart and generate a single-use confirmation ID."""

    address_id: uuid.UUID | None = None
    order_budget: int | None = Field(default=None, ge=0, le=100_000)


class OrderPreviewItemOut(BaseModel):
    """Authoritative preview line item."""

    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int


class OrderPreviewOut(BaseModel):
    """Order preview response with backend-owned confirmation ID."""

    confirmation_id: uuid.UUID
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[OrderPreviewItemOut]
    total_amount: int
    eta_minutes: int
    delivery_address_snapshot: dict[str, Any]
    diet_checked: str
    allergens_checked: list[str]
    requires_high_value_confirmation: bool
    high_value_threshold_inr: int


class OrderConfirmRequest(BaseModel):
    """Confirm and place an order using a valid confirmation ID."""

    confirmation_id: uuid.UUID
    high_value_acknowledged: bool = False


class OrderItemOut(BaseModel):
    """Immutable order line item snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int


class OrderOut(BaseModel):
    """Serialized order snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    restaurant_id: str
    restaurant_name: str
    delivery_address_snapshot: dict[str, Any]
    status: str
    total_amount: int
    eta_minutes: int
    status_updated_at: datetime
    created_at: datetime
    items: list[OrderItemOut]
