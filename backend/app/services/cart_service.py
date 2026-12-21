import uuid

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.commerce.errors import CommerceError
from app.commerce.eta import calculate_eta_minutes
from app.commerce.guardrails import (
    check_allergen_safety,
    check_diet_eligibility,
    check_restaurant_open,
    enforce_budget,
    evaluate_budget,
)
from app.models.cart import Cart, CartItem
from app.models.catalog import Dish, Restaurant
from app.models.user import Address, User
from app.schemas.commerce import CartItemOut, CartOut
from app.services.confirmation_service import invalidate_user_confirmations


def _get_or_create_cart(db: Session, user: User) -> Cart:
    cart = db.scalar(
        select(Cart).options(selectinload(Cart.items)).where(Cart.user_id == user.id)
    )
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.flush()
    return cart


def get_default_address(db: Session, user: User) -> Address | None:
    """Return user's default address (or first address) for ETA calculation."""
    return db.scalar(
        select(Address)
        .where(Address.user_id == user.id)
        .order_by(Address.is_default.desc(), Address.created_at.asc())
    )


def _serialize_cart(db: Session, user: User, cart: Cart) -> CartOut:
    assert user.profile is not None
    if not cart.items:
        return CartOut(
            id=cart.id,
            restaurant_id=None,
            restaurant_name=None,
            items=[],
            total_amount=0,
            eta_minutes=None,
            requires_high_value_confirmation=False,
        )

    dish_ids = [item.dish_id for item in cart.items]
    dishes = {
        d.id: d for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()
    }
    restaurant = db.get(Restaurant, cart.restaurant_id) if cart.restaurant_id else None

    out_items: list[CartItemOut] = []
    total_amount = 0
    max_prep = 0
    for item in sorted(cart.items, key=lambda i: i.created_at):
        dish = dishes[item.dish_id]
        line_total = dish.price * item.quantity
        total_amount += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        out_items.append(
            CartItemOut(
                id=item.id,
                dish_id=dish.id,
                dish_name=dish.name,
                unit_price=dish.price,
                quantity=item.quantity,
                line_total=line_total,
            )
        )

    eta: int | None = None
    address = get_default_address(db, user)
    if restaurant is not None and address is not None:
        eta = calculate_eta_minutes(
            max_prep,
            restaurant.latitude,
            restaurant.longitude,
            address.latitude,
            address.longitude,
        )

    budget_eval = evaluate_budget(total_amount, user.profile.default_budget)
    return CartOut(
        id=cart.id,
        restaurant_id=cart.restaurant_id,
        restaurant_name=restaurant.name if restaurant else None,
        items=out_items,
        total_amount=total_amount,
        eta_minutes=eta,
        requires_high_value_confirmation=budget_eval.requires_high_value_confirmation,
    )


def get_cart(db: Session, user: User) -> CartOut:
    """Return the authenticated user's active cart."""
    cart = _get_or_create_cart(db, user)
    db.commit()
    return _serialize_cart(db, user, cart)


def add_cart_item(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int,
    replace_cart: bool = False,
) -> CartOut:
    """Add a dish to the user's cart, enforcing open restaurant, diet, allergens, and budget."""
    assert user.profile is not None
    if quantity <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Quantity must be positive",
        )

    dish = db.get(Dish, dish_id)
    if dish is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Dish {dish_id} not found"
        )
    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant {dish.restaurant_id} not found",
        )

    check_restaurant_open(restaurant)
    check_diet_eligibility(user.profile.diet, dish)
    check_allergen_safety(user.profile.allergens, dish)

    cart = _get_or_create_cart(db, user)
    if cart.restaurant_id is not None and cart.restaurant_id != restaurant.id and cart.items:
        if not replace_cart:
            raise CommerceError(
                "CART_RESTAURANT_CONFLICT",
                (
                    f"Cart already contains items from restaurant {cart.restaurant_id}. "
                    "Clear cart or pass replace_cart=true to switch restaurants."
                ),
                status_code=status.HTTP_409_CONFLICT,
            )
        db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
        cart.items.clear()

    cart.restaurant_id = restaurant.id
    existing_item = next((i for i in cart.items if i.dish_id == dish.id), None)
    if existing_item is not None:
        existing_item.quantity += quantity
    else:
        item = CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity)
        db.add(item)
        cart.items.append(item)

    db.flush()
    projected = _serialize_cart(db, user, cart)
    try:
        enforce_budget(projected.total_amount, user.profile.default_budget)
    except CommerceError:
        db.rollback()
        raise
    invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(cart)
    return _serialize_cart(db, user, cart)


def update_cart_item(db: Session, user: User, item_id: uuid.UUID, quantity: int) -> CartOut:
    """Update quantity of a cart item owned by the authenticated user."""
    assert user.profile is not None
    if quantity <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Quantity must be positive",
        )

    cart = _get_or_create_cart(db, user)
    item = next((i for i in cart.items if i.id == item_id), None)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Cart item {item_id} not found"
        )

    item.quantity = quantity
    db.flush()
    projected = _serialize_cart(db, user, cart)
    try:
        enforce_budget(projected.total_amount, user.profile.default_budget)
    except CommerceError:
        db.rollback()
        raise
    invalidate_user_confirmations(db, user.id)
    db.commit()
    db.refresh(cart)
    return _serialize_cart(db, user, cart)


def delete_cart_item(db: Session, user: User, item_id: uuid.UUID) -> CartOut:
    """Remove an item from the authenticated user's cart."""
    cart = _get_or_create_cart(db, user)
    item = next((i for i in cart.items if i.id == item_id), None)
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Cart item {item_id} not found"
        )

    db.delete(item)
    cart.items.remove(item)
    if not cart.items:
        cart.restaurant_id = None
    invalidate_user_confirmations(db, user.id)
    db.commit()
    return _serialize_cart(db, user, cart)


def clear_cart(db: Session, user: User) -> CartOut:
    """Remove all items from the authenticated user's cart."""
    cart = _get_or_create_cart(db, user)
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    cart.items.clear()
    cart.restaurant_id = None
    invalidate_user_confirmations(db, user.id)
    db.commit()
    return _serialize_cart(db, user, cart)


def set_cart_dish_quantity(db: Session, user: User, *, dish_id: str, quantity: int) -> CartOut:
    """Set exact quantity for a dish in the cart, or remove it if quantity is 0."""
    if quantity < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Quantity cannot be negative",
        )
    cart = _get_or_create_cart(db, user)
    item = next((i for i in cart.items if i.dish_id == dish_id), None)
    if item is None:
        if quantity == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Dish {dish_id} is not in your cart",
            )
        return add_cart_item(db, user, dish_id=dish_id, quantity=quantity)
    if quantity == 0:
        return delete_cart_item(db, user, item.id)
    return update_cart_item(db, user, item.id, quantity)
