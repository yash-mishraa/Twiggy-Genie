import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.commerce.eta import calculate_eta_minutes
from app.commerce.guardrails import (
    check_allergen_safety,
    check_diet_eligibility,
    check_restaurant_open,
    enforce_budget,
)
from app.core.constants import (
    ALLOWED_ORDER_TRANSITIONS,
    CANCELLABLE_ORDER_STATUSES,
    ORDER_STATUS_ACCEPTED,
    ORDER_STATUS_CANCELLED,
    ORDER_STATUS_DELIVERED,
    ORDER_STATUS_OUT_FOR_DELIVERY,
    ORDER_STATUS_PLACED,
    ORDER_STATUS_PREPARING,
)
from app.models.cart import Cart, CartItem
from app.models.catalog import Dish, Restaurant
from app.models.order import Order, OrderItem
from app.models.user import Address, User
from app.services.cart_service import get_default_address

_NEXT_SIMULATED_STATUS: dict[str, str] = {
    ORDER_STATUS_PLACED: ORDER_STATUS_ACCEPTED,
    ORDER_STATUS_ACCEPTED: ORDER_STATUS_PREPARING,
    ORDER_STATUS_PREPARING: ORDER_STATUS_OUT_FOR_DELIVERY,
    ORDER_STATUS_OUT_FOR_DELIVERY: ORDER_STATUS_DELIVERED,
}


def create_order_from_cart(
    db: Session,
    user: User,
    *,
    address_id: uuid.UUID | None = None,
) -> Order:
    """Create an immutable order snapshot from the user's cart (M2 lifecycle foundation)."""
    assert user.profile is not None
    cart = db.scalar(
        select(Cart).options(selectinload(Cart.items)).where(Cart.user_id == user.id)
    )
    if cart is None or not cart.items or cart.restaurant_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Cart is empty"
        )

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Cart restaurant not found"
        )
    check_restaurant_open(restaurant)

    if address_id is not None:
        address = db.scalar(
            select(Address).where(Address.id == address_id, Address.user_id == user.id)
        )
        if address is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Delivery address not found"
            )
    else:
        address = get_default_address(db, user)
        if address is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No delivery address configured",
            )

    dish_ids = [i.dish_id for i in cart.items]
    dishes = {d.id: d for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()}

    total_amount = 0
    max_prep = 0
    order_items: list[OrderItem] = []
    for item in cart.items:
        dish = dishes[item.dish_id]
        check_diet_eligibility(user.profile.diet, dish)
        check_allergen_safety(user.profile.allergens, dish)
        total_amount += dish.price * item.quantity
        max_prep = max(max_prep, dish.prep_minutes)
        order_items.append(
            OrderItem(
                dish_id=dish.id,
                dish_name=dish.name,
                unit_price=dish.price,
                quantity=item.quantity,
            )
        )

    enforce_budget(total_amount, user.profile.default_budget)
    eta = calculate_eta_minutes(
        max_prep,
        restaurant.latitude,
        restaurant.longitude,
        address.latitude,
        address.longitude,
    )
    now = datetime.now(UTC)
    order = Order(
        user_id=user.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        address_id=address.id,
        delivery_address_snapshot={
            "label": address.label,
            "address_line": address.address_line,
            "city": address.city,
            "latitude": address.latitude,
            "longitude": address.longitude,
        },
        status=ORDER_STATUS_PLACED,
        total_amount=total_amount,
        eta_minutes=eta,
        status_updated_at=now,
        items=order_items,
    )
    db.add(order)
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.restaurant_id = None
    db.commit()
    db.refresh(order)
    return db.scalar(
        select(Order).options(selectinload(Order.items)).where(Order.id == order.id)
    ) or order


def list_orders(db: Session, user: User) -> list[Order]:
    """List orders owned by the authenticated user."""
    return list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc())
        ).all()
    )


def get_order(db: Session, user: User, order_id: uuid.UUID) -> Order:
    """Fetch an order owned by the authenticated user."""
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id, Order.user_id == user.id)
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Order {order_id} not found"
        )
    return order


def transition_order_status(
    db: Session,
    order: Order,
    target_status: str,
    *,
    now: datetime | None = None,
) -> Order:
    """Transition an order along the allowed lifecycle state machine."""
    allowed = ALLOWED_ORDER_TRANSITIONS.get(order.status, frozenset())
    if target_status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot transition order from {order.status} to {target_status}",
        )
    order.status = target_status
    order.status_updated_at = now or datetime.now(UTC)
    db.commit()
    db.refresh(order)
    return order


def cancel_order(db: Session, user: User, order_id: uuid.UUID) -> Order:
    """Cancel an order if owned by the user and still in a cancellable state."""
    order = get_order(db, user, order_id)
    if order.status not in CANCELLABLE_ORDER_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Order in status {order.status} can no longer be cancelled",
        )
    return transition_order_status(db, order, ORDER_STATUS_CANCELLED)


def simulate_due_orders(
    db: Session,
    *,
    now: datetime | None = None,
    step_seconds: int = 30,
) -> int:
    """Deterministically advance due orders one lifecycle step based on status_updated_at."""
    current_time = now or datetime.now(UTC)
    cutoff = current_time - timedelta(seconds=step_seconds)
    due_orders = db.scalars(
        select(Order).where(
            Order.status.in_(list(_NEXT_SIMULATED_STATUS.keys())),
            Order.status_updated_at <= cutoff,
        )
    ).all()
    advanced = 0
    for order in due_orders:
        next_status = _NEXT_SIMULATED_STATUS.get(order.status)
        if next_status is not None:
            order.status = next_status
            order.status_updated_at = current_time
            advanced += 1
    if advanced:
        db.commit()
    return advanced
