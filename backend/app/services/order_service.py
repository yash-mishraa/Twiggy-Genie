import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.commerce.errors import CommerceError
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
from app.models.order import Order
from app.models.user import User
from app.services.order_events import order_event_bus

_NEXT_SIMULATED_STATUS: dict[str, str] = {
    ORDER_STATUS_PLACED: ORDER_STATUS_ACCEPTED,
    ORDER_STATUS_ACCEPTED: ORDER_STATUS_PREPARING,
    ORDER_STATUS_PREPARING: ORDER_STATUS_OUT_FOR_DELIVERY,
    ORDER_STATUS_OUT_FOR_DELIVERY: ORDER_STATUS_DELIVERED,
}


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
        raise CommerceError(
            "ORDER_NOT_FOUND",
            f"Order {order_id} not found",
            status_code=status.HTTP_404_NOT_FOUND,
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
        raise CommerceError(
            "INVALID_ORDER_TRANSITION",
            f"Cannot transition order from {order.status} to {target_status}",
            status_code=status.HTTP_409_CONFLICT,
        )
    order.status = target_status
    order.status_updated_at = now or datetime.now(UTC)
    db.commit()
    db.refresh(order)
    order_event_bus.publish_order_status(order)
    return order


def cancel_order(db: Session, user: User, order_id: uuid.UUID) -> Order:
    """Cancel an order if owned by the user and still in a cancellable state."""
    order = get_order(db, user, order_id)
    if order.status not in CANCELLABLE_ORDER_STATUSES:
        raise CommerceError(
            "ORDER_NOT_CANCELLABLE",
            f"Order in status {order.status} can no longer be cancelled",
            status_code=status.HTTP_409_CONFLICT,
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
        select(Order)
        .where(
            Order.status.in_(list(_NEXT_SIMULATED_STATUS.keys())),
            Order.status_updated_at <= cutoff,
        )
        .with_for_update(skip_locked=True)
    ).all()
    advanced_orders: list[Order] = []
    for order in due_orders:
        next_status = _NEXT_SIMULATED_STATUS.get(order.status)
        if next_status is not None:
            order.status = next_status
            order.status_updated_at = current_time
            advanced_orders.append(order)
    if advanced_orders:
        db.commit()
        for order in advanced_orders:
            order_event_bus.publish_order_status(order)
    return len(advanced_orders)
