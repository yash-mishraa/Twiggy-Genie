import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import (
    OrderConfirmRequest,
    OrderOut,
    OrderPreviewItemOut,
    OrderPreviewOut,
    OrderPreviewRequest,
)
from app.services.confirmation_service import confirm_and_place_order, create_order_preview
from app.services.order_service import cancel_order, get_order, list_orders, simulate_due_orders

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview", response_model=OrderPreviewOut)
def preview_user_order(
    payload: OrderPreviewRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewOut:
    """Preview cart and generate a short-lived, single-use confirmation ID."""
    preview = create_order_preview(
        db,
        user,
        address_id=payload.address_id if payload else None,
        order_budget=payload.order_budget if payload else None,
    )
    return OrderPreviewOut(
        confirmation_id=preview.confirmation_id,
        expires_at=preview.expires_at,
        restaurant_id=preview.restaurant_id,
        restaurant_name=preview.restaurant_name,
        items=[
            OrderPreviewItemOut(
                dish_id=i.dish_id,
                dish_name=i.dish_name,
                unit_price=i.unit_price,
                quantity=i.quantity,
                line_total=i.line_total,
            )
            for i in preview.items
        ],
        total_amount=preview.total_amount,
        eta_minutes=preview.eta_minutes,
        delivery_address_snapshot=preview.delivery_address_snapshot,
        diet_checked=preview.diet_checked,
        allergens_checked=preview.allergens_checked,
        requires_high_value_confirmation=preview.requires_high_value_confirmation,
        high_value_threshold_inr=preview.high_value_threshold_inr,
    )


@router.post("/confirm", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def confirm_user_order(
    payload: OrderConfirmRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Place an order by atomically consuming a valid confirmation ID."""
    order = confirm_and_place_order(
        db,
        user,
        confirmation_id=payload.confirmation_id,
        high_value_acknowledged=payload.high_value_acknowledged,
    )
    return OrderOut.model_validate(order)


@router.get("", response_model=list[OrderOut])
def get_user_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[OrderOut]:
    """List orders owned by the authenticated user."""
    return [OrderOut.model_validate(o) for o in list_orders(db, user)]


@router.get("/{order_id}", response_model=OrderOut)
def get_order_detail(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Fetch a single order owned by the authenticated user."""
    simulate_due_orders(db, step_seconds=30)
    return OrderOut.model_validate(get_order(db, user, order_id))


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_user_order(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Cancel an order if it is still in PLACED or ACCEPTED status."""
    return OrderOut.model_validate(cancel_order(db, user, order_id))
