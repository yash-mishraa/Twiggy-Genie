import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import CartAddItemRequest, CartOut, CartUpdateItemRequest
from app.services.cart_service import (
    add_cart_item,
    clear_cart,
    delete_cart_item,
    get_cart,
    update_cart_item,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartOut)
def read_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Get the authenticated user's active cart."""
    return get_cart(db, user)


@router.post("/items", response_model=CartOut)
def add_item(
    payload: CartAddItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Add a dish to the cart, enforcing open restaurant, diet, allergens, and budget."""
    return add_cart_item(
        db,
        user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        replace_cart=payload.replace_cart,
    )


@router.patch("/items/{item_id}", response_model=CartOut)
def update_item(
    item_id: uuid.UUID,
    payload: CartUpdateItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Update the quantity of a cart item."""
    return update_cart_item(db, user, item_id, payload.quantity)


@router.delete("/items/{item_id}", response_model=CartOut)
def remove_item(
    item_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Remove an item from the cart."""
    return delete_cart_item(db, user, item_id)


@router.delete("", response_model=CartOut)
def empty_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CartOut:
    """Clear all items from the authenticated user's cart."""
    return clear_cart(db, user)
