import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import OrderCreateRequest, OrderOut
from app.services.order_service import (
    cancel_order,
    create_order_from_cart,
    get_order,
    list_orders,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def place_order_m2(
    payload: OrderCreateRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Create an order snapshot from the user's cart (M2 lifecycle foundation)."""
    order = create_order_from_cart(
        db,
        user,
        address_id=payload.address_id if payload else None,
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
    return OrderOut.model_validate(get_order(db, user, order_id))


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_user_order(
    order_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Cancel an order if it is still in PLACED or ACCEPTED status."""
    return OrderOut.model_validate(cancel_order(db, user, order_id))
