from datetime import datetime
from typing import Any

from pydantic import BaseModel


class McpDishSummary(BaseModel):
    """Dish summary returned by search_restaurants."""

    dish_id: str
    name: str
    restaurant_id: str
    restaurant_name: str
    city: str
    cuisine: str
    restaurant_rating: float
    is_open: bool
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    estimated_eta_minutes: int | None = None


class SearchRestaurantsResult(BaseModel):
    """Structured output for search_restaurants."""

    total: int
    items: list[McpDishSummary]


class McpMenuDish(BaseModel):
    """Menu dish with eligibility indicator for the authenticated user."""

    id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    prep_minutes: int
    rating: float
    eligible_for_user: bool
    ineligibility_reason: str | None = None


class GetMenuResult(BaseModel):
    """Structured output for get_menu."""

    restaurant_id: str
    restaurant_name: str
    city: str
    cuisine: str
    is_open: bool
    total: int
    dishes: list[McpMenuDish]


class McpCartItem(BaseModel):
    """Line item in MCP cart responses."""

    item_id: str
    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int


class CartResult(BaseModel):
    """Structured output for add_to_cart and view_cart."""

    restaurant_id: str | None
    restaurant_name: str | None
    items: list[McpCartItem]
    total_amount: int
    eta_minutes: int | None
    requires_high_value_confirmation: bool


class PreviewOrderResult(BaseModel):
    """Structured output for preview_order."""

    confirmation_id: str
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[dict[str, Any]]
    total_amount: int
    eta_minutes: int
    delivery_address: dict[str, Any]
    diet_checked: str
    allergens_checked: list[str]
    requires_high_value_confirmation: bool
    high_value_threshold_inr: int
    message: str


class OrderResult(BaseModel):
    """Structured output for place_order, track_order, and cancel_order."""

    order_id: str
    restaurant_id: str
    restaurant_name: str
    status: str
    total_amount: int
    eta_minutes: int
    delivery_address: dict[str, Any]
    status_updated_at: datetime
    created_at: datetime
    items: list[dict[str, Any]]
