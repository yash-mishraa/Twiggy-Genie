import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, selectinload

from app.commerce.errors import CommerceError
from app.commerce.eta import calculate_eta_minutes
from app.commerce.guardrails import (
    check_allergen_safety,
    check_diet_eligibility,
    check_restaurant_open,
    enforce_budget,
)
from app.core.constants import (
    CONFIRMATION_TTL_MINUTES,
    HIGH_VALUE_ORDER_THRESHOLD_INR,
    ORDER_STATUS_PLACED,
)
from app.models.cart import Cart, CartItem
from app.models.catalog import Dish, Restaurant
from app.models.order import Order, OrderConfirmation, OrderItem
from app.models.user import Address, User
from app.services.order_events import order_event_bus
from app.services.preference_service import record_order_preferences


@dataclass(frozen=True)
class PreviewItem:
    """Authoritative preview line item."""

    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int


@dataclass(frozen=True)
class OrderPreviewResult:
    """Full preview payload returned before order placement."""

    confirmation_id: uuid.UUID
    expires_at: datetime
    restaurant_id: str
    restaurant_name: str
    items: list[PreviewItem]
    total_amount: int
    eta_minutes: int
    delivery_address_snapshot: dict[str, Any]
    diet_checked: str
    allergens_checked: list[str]
    requires_high_value_confirmation: bool
    high_value_threshold_inr: int


def compute_cart_snapshot_hash(
    restaurant_id: str,
    items: list[tuple[str, int, int]],
    address_snapshot: dict[str, Any],
) -> str:
    """Compute deterministic SHA-256 digest of the exact order snapshot."""
    canonical = {
        "restaurant_id": restaurant_id,
        "items": sorted((did, qty, price) for did, qty, price in items),
        "address": address_snapshot,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def invalidate_user_confirmations(db: Session, user_id: uuid.UUID) -> None:
    """Invalidate all unused, un-invalidated confirmations for a user."""
    now = datetime.now(UTC)
    db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.user_id == user_id,
            OrderConfirmation.used_at.is_(None),
            OrderConfirmation.invalidated_at.is_(None),
        )
        .values(invalidated_at=now)
    )


def _resolve_address(db: Session, user: User, address_id: uuid.UUID | None) -> Address:
    if address_id is not None:
        address = db.scalar(
            select(Address).where(Address.id == address_id, Address.user_id == user.id)
        )
        if address is None:
            raise CommerceError(
                "ADDRESS_NOT_FOUND",
                "Delivery address not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return address

    address = db.scalar(
        select(Address)
        .where(Address.user_id == user.id)
        .order_by(Address.is_default.desc(), Address.created_at.asc())
    )
    if address is None:
        raise CommerceError(
            "ADDRESS_REQUIRED",
            "No delivery address configured for user",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return address


def _address_snapshot(address: Address) -> dict[str, Any]:
    return {
        "address_id": str(address.id),
        "label": address.label,
        "address_line": address.address_line,
        "city": address.city,
        "latitude": address.latitude,
        "longitude": address.longitude,
    }


def create_order_preview(
    db: Session,
    user: User,
    *,
    address_id: uuid.UUID | None = None,
    order_budget: int | None = None,
) -> OrderPreviewResult:
    """Validate cart and profile, compute snapshot hash, and persist a short-lived confirmation."""
    assert user.profile is not None
    cart = db.scalar(
        select(Cart).options(selectinload(Cart.items)).where(Cart.user_id == user.id)
    )
    if cart is None or not cart.items or cart.restaurant_id is None:
        raise CommerceError("CART_EMPTY", "Cart is empty")

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError(
            "RESTAURANT_NOT_FOUND",
            "Cart restaurant not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    check_restaurant_open(restaurant)
    address = _resolve_address(db, user, address_id)
    addr_snap = _address_snapshot(address)

    dish_ids = [i.dish_id for i in cart.items]
    dishes = {d.id: d for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()}

    preview_items: list[PreviewItem] = []
    hash_items: list[tuple[str, int, int]] = []
    total_amount = 0
    max_prep = 0
    for item in sorted(cart.items, key=lambda i: i.dish_id):
        dish = dishes[item.dish_id]
        check_diet_eligibility(user.profile.diet, dish)
        check_allergen_safety(user.profile.allergens, dish)
        line_total = dish.price * item.quantity
        total_amount += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        preview_items.append(
            PreviewItem(
                dish_id=dish.id,
                dish_name=dish.name,
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=line_total,
            )
        )
        hash_items.append((dish.id, item.quantity, dish.price))

    budget_eval = enforce_budget(total_amount, user.profile.default_budget, order_budget)
    eta = calculate_eta_minutes(
        max_prep,
        restaurant.latitude,
        restaurant.longitude,
        address.latitude,
        address.longitude,
    )
    snapshot_hash = compute_cart_snapshot_hash(restaurant.id, hash_items, addr_snap)

    invalidate_user_confirmations(db, user.id)
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=CONFIRMATION_TTL_MINUTES)
    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_snapshot_hash=snapshot_hash,
        total_amount=total_amount,
        delivery_address_snapshot=addr_snap,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return OrderPreviewResult(
        confirmation_id=confirmation.id,
        expires_at=expires_at,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=preview_items,
        total_amount=total_amount,
        eta_minutes=eta,
        delivery_address_snapshot=addr_snap,
        diet_checked=user.profile.diet,
        allergens_checked=list(user.profile.allergens),
        requires_high_value_confirmation=budget_eval.requires_high_value_confirmation,
        high_value_threshold_inr=HIGH_VALUE_ORDER_THRESHOLD_INR,
    )


def confirm_and_place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: uuid.UUID,
    high_value_acknowledged: bool = False,
) -> Order:
    """Atomically validate and consume a confirmation ID, creating an immutable order snapshot."""
    assert user.profile is not None
    now = datetime.now(UTC)

    confirmation = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.id == confirmation_id)
        .with_for_update()
    )
    if confirmation is None or confirmation.user_id != user.id:
        raise CommerceError(
            "CONFIRMATION_NOT_FOUND",
            "Order confirmation not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if confirmation.used_at is not None:
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "Order confirmation has already been used",
            status_code=status.HTTP_409_CONFLICT,
        )
    if confirmation.invalidated_at is not None:
        raise CommerceError(
            "CONFIRMATION_INVALIDATED",
            "Order confirmation was invalidated by a cart or profile change",
            status_code=status.HTTP_409_CONFLICT,
        )
    if confirmation.expires_at <= now:
        raise CommerceError(
            "CONFIRMATION_EXPIRED",
            "Order confirmation has expired; please preview the order again",
            status_code=status.HTTP_409_CONFLICT,
        )

    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items))
        .where(Cart.user_id == user.id)
        .with_for_update()
    )
    if cart is None or not cart.items or cart.restaurant_id is None:
        raise CommerceError("CART_EMPTY", "Cart is empty")

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise CommerceError(
            "RESTAURANT_NOT_FOUND",
            "Cart restaurant not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    check_restaurant_open(restaurant)

    dish_ids = [i.dish_id for i in cart.items]
    dishes = {d.id: d for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()}

    total_amount = 0
    max_prep = 0
    hash_items: list[tuple[str, int, int]] = []
    order_items: list[OrderItem] = []
    for item in sorted(cart.items, key=lambda i: i.dish_id):
        dish = dishes[item.dish_id]
        check_diet_eligibility(user.profile.diet, dish)
        check_allergen_safety(user.profile.allergens, dish)
        total_amount += dish.price * item.quantity
        max_prep = max(max_prep, dish.prep_minutes)
        hash_items.append((dish.id, item.quantity, dish.price))
        order_items.append(
            OrderItem(
                dish_id=dish.id,
                dish_name=dish.name,
                unit_price=dish.price,
                quantity=item.quantity,
            )
        )

    enforce_budget(total_amount, user.profile.default_budget)

    addr_snap = confirmation.delivery_address_snapshot
    current_hash = compute_cart_snapshot_hash(restaurant.id, hash_items, addr_snap)
    if current_hash != confirmation.cart_snapshot_hash or total_amount != confirmation.total_amount:
        confirmation.invalidated_at = now
        db.commit()
        raise CommerceError(
            "CONFIRMATION_INVALIDATED",
            "Cart contents or prices changed since preview; please preview again",
            status_code=status.HTTP_409_CONFLICT,
        )

    if total_amount > HIGH_VALUE_ORDER_THRESHOLD_INR and not high_value_acknowledged:
        raise CommerceError(
            "HIGH_VALUE_ACKNOWLEDGEMENT_REQUIRED",
            (
                f"Order total ₹{total_amount} exceeds ₹{HIGH_VALUE_ORDER_THRESHOLD_INR}. "
                "Explicit high-value acknowledgement is required before placing this order."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    eta = calculate_eta_minutes(
        max_prep,
        restaurant.latitude,
        restaurant.longitude,
        float(addr_snap["latitude"]),
        float(addr_snap["longitude"]),
    )
    raw_addr_id = addr_snap.get("address_id")
    addr_uuid = uuid.UUID(raw_addr_id) if isinstance(raw_addr_id, str) else None

    confirmation.used_at = now
    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        address_id=addr_uuid,
        delivery_address_snapshot=addr_snap,
        status=ORDER_STATUS_PLACED,
        total_amount=total_amount,
        eta_minutes=eta,
        status_updated_at=now,
        items=order_items,
    )
    db.add(order)
    db.flush()
    record_order_preferences(db, order)
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None
    db.commit()
    loaded = (
        db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == order.id))
        or order
    )
    order_event_bus.publish_order_status(loaded)
    return loaded
