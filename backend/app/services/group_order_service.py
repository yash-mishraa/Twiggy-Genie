import hashlib
import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import select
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
from app.models.catalog import Dish, Restaurant
from app.models.group_order import GroupOrder, GroupOrderItem, GroupParticipant
from app.models.order import Order, OrderConfirmation, OrderItem
from app.models.user import User
from app.schemas.commerce import OrderPreviewItemOut, OrderPreviewOut
from app.schemas.group_order import GroupItemOut, GroupOrderOut, GroupParticipantOut
from app.services.confirmation_service import _resolve_address
from app.services.order_events import order_event_bus
from app.services.preference_service import record_order_preferences

GROUP_TTL_HOURS = 2


def _load_group_for_member(
    db: Session, user: User, group_id: uuid.UUID, *, for_update: bool = False
) -> GroupOrder:
    stmt = (
        select(GroupOrder)
        .options(selectinload(GroupOrder.participants), selectinload(GroupOrder.items))
        .where(GroupOrder.id == group_id)
        .execution_options(populate_existing=True)
    )
    if for_update:
        stmt = stmt.with_for_update()
    group = db.scalar(stmt)
    if group is None:
        raise CommerceError(
            "GROUP_NOT_FOUND", "Group order not found", status_code=status.HTTP_404_NOT_FOUND
        )
    if not any(p.user_id == user.id for p in group.participants):
        raise CommerceError(
            "GROUP_ACCESS_DENIED",
            "You are not a participant in this group order",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    now = datetime.now(UTC)
    if group.status == "OPEN" and group.expires_at <= now:
        group.status = "EXPIRED"
        db.commit()
    return group


def _require_host(group: GroupOrder, user: User) -> None:
    if group.host_user_id != user.id:
        raise CommerceError(
            "GROUP_HOST_REQUIRED",
            "Only the group host can perform this action",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def serialize_group(group: GroupOrder) -> GroupOrderOut:
    """Serialize consolidated group cart and informational participant splits."""
    names_by_pid = {p.id: p.display_name for p in group.participants}
    subtotals: dict[uuid.UUID, int] = {p.id: 0 for p in group.participants}
    item_outs: list[GroupItemOut] = []
    subtotal = 0
    for item in group.items:
        line_total = item.unit_price * item.quantity
        subtotal += line_total
        subtotals[item.participant_id] = subtotals.get(item.participant_id, 0) + line_total
        item_outs.append(
            GroupItemOut(
                id=item.id,
                participant_id=item.participant_id,
                user_id=item.user_id,
                participant_name=names_by_pid.get(item.participant_id, "Participant"),
                dish_id=item.dish_id,
                dish_name=item.dish_name,
                unit_price=item.unit_price,
                quantity=item.quantity,
                line_total=line_total,
                special_instructions=item.special_instructions,
            )
        )
    part_outs = [
        GroupParticipantOut(
            id=p.id,
            user_id=p.user_id,
            display_name=p.display_name,
            role=p.role,
            subtotal=subtotals.get(p.id, 0),
        )
        for p in group.participants
    ]
    return GroupOrderOut(
        id=group.id,
        host_user_id=group.host_user_id,
        join_code=group.join_code,
        title=group.title,
        restaurant_id=group.restaurant_id,
        restaurant_name=group.restaurant_name,
        status=group.status,
        expires_at=group.expires_at,
        final_order_id=group.final_order_id,
        participants=part_outs,
        items=item_outs,
        subtotal=subtotal,
        delivery_fee=0,
        taxes=0,
        discount=0,
        total_amount=subtotal,
        host_funded=True,
    )


def list_user_groups(db: Session, user: User) -> list[GroupOrderOut]:
    """List all group orders the authenticated user belongs to."""
    group_ids = list(
        db.scalars(
            select(GroupParticipant.group_id).where(GroupParticipant.user_id == user.id)
        ).all()
    )
    if not group_ids:
        return []
    groups = db.scalars(
        select(GroupOrder)
        .options(selectinload(GroupOrder.participants), selectinload(GroupOrder.items))
        .where(GroupOrder.id.in_(group_ids))
        .order_by(GroupOrder.created_at.desc())
    ).all()
    return [serialize_group(g) for g in groups]


def create_group_order(
    db: Session, host_user: User, *, title: str, display_name: str
) -> GroupOrderOut:
    """Create an OPEN group order with an unguessable join code."""
    now = datetime.now(UTC)
    group = GroupOrder(
        host_user_id=host_user.id,
        join_code=secrets.token_urlsafe(9),
        title=title.strip() or "Group Order",
        status="OPEN",
        expires_at=now + timedelta(hours=GROUP_TTL_HOURS),
    )
    db.add(group)
    db.flush()
    db.add(
        GroupParticipant(
            group_id=group.id,
            user_id=host_user.id,
            display_name=display_name.strip() or "Host",
            role="host",
        )
    )
    db.commit()
    return serialize_group(_load_group_for_member(db, host_user, group.id))


def join_group_order(
    db: Session, user: User, *, join_code: str, display_name: str
) -> GroupOrderOut:
    """Join an existing OPEN, unexpired group order via its join code."""
    group = db.scalar(
        select(GroupOrder)
        .options(selectinload(GroupOrder.participants), selectinload(GroupOrder.items))
        .where(GroupOrder.join_code == join_code.strip())
        .with_for_update()
    )
    if group is None:
        raise CommerceError(
            "GROUP_NOT_FOUND", "Invalid group join code", status_code=status.HTTP_404_NOT_FOUND
        )
    if group.expires_at <= datetime.now(UTC):
        group.status = "EXPIRED"
        db.commit()
        raise CommerceError(
            "GROUP_EXPIRED",
            "Group order invitation has expired",
            status_code=status.HTTP_409_CONFLICT,
        )
    if group.status != "OPEN":
        raise CommerceError(
            "GROUP_NOT_OPEN",
            f"Group order is {group.status} and cannot accept new participants",
            status_code=status.HTTP_409_CONFLICT,
        )
    if not any(p.user_id == user.id for p in group.participants):
        db.add(
            GroupParticipant(
                group_id=group.id,
                user_id=user.id,
                display_name=display_name.strip() or "Guest",
                role="member",
            )
        )
        db.commit()
    return serialize_group(_load_group_for_member(db, user, group.id))


def get_group_order(db: Session, user: User, group_id: uuid.UUID) -> GroupOrderOut:
    """Return group order detail for an authenticated participant."""
    return serialize_group(_load_group_for_member(db, user, group_id))


def add_group_item(
    db: Session,
    user: User,
    group_id: uuid.UUID,
    *,
    dish_id: str,
    quantity: int,
    special_instructions: str | None = None,
) -> GroupOrderOut:
    """Add a dish to the participant's portion of an OPEN group order."""
    group = _load_group_for_member(db, user, group_id, for_update=True)
    if group.status != "OPEN":
        raise CommerceError(
            "GROUP_LOCKED",
            f"Group order is {group.status}; items can no longer be modified",
            status_code=status.HTTP_409_CONFLICT,
        )
    dish = db.scalar(select(Dish).where(Dish.id == dish_id))
    if dish is None:
        raise CommerceError(
            "DISH_NOT_FOUND", f"Dish {dish_id} not found", status_code=status.HTTP_404_NOT_FOUND
        )
    restaurant = db.scalar(select(Restaurant).where(Restaurant.id == dish.restaurant_id))
    if restaurant is None:
        raise CommerceError(
            "RESTAURANT_NOT_FOUND", "Restaurant not found", status_code=status.HTTP_404_NOT_FOUND
        )

    check_restaurant_open(restaurant)
    assert user.profile is not None
    check_diet_eligibility(user.profile.diet, dish)
    check_allergen_safety(user.profile.allergens, dish)

    if group.restaurant_id is not None and group.restaurant_id != restaurant.id:
        raise CommerceError(
            "SINGLE_RESTAURANT_CART",
            f"Group order is locked to {group.restaurant_name}; cannot mix restaurants.",
            status_code=status.HTTP_409_CONFLICT,
        )
    group.restaurant_id = restaurant.id
    group.restaurant_name = restaurant.name

    participant = next(p for p in group.participants if p.user_id == user.id)
    existing = next(
        (
            i
            for i in group.items
            if i.participant_id == participant.id and i.dish_id == dish.id
        ),
        None,
    )
    if existing is not None:
        existing.quantity += quantity
        existing.unit_price = dish.price
        if special_instructions is not None:
            existing.special_instructions = special_instructions
    else:
        db.add(
            GroupOrderItem(
                group_id=group.id,
                participant_id=participant.id,
                user_id=user.id,
                dish_id=dish.id,
                dish_name=dish.name,
                unit_price=dish.price,
                quantity=quantity,
                special_instructions=special_instructions,
            )
        )
    db.commit()
    return serialize_group(_load_group_for_member(db, user, group.id))


def remove_group_item(
    db: Session, user: User, group_id: uuid.UUID, item_id: uuid.UUID
) -> GroupOrderOut:
    """Remove an item (own item for member, or any item for host) while group is OPEN."""
    group = _load_group_for_member(db, user, group_id, for_update=True)
    if group.status != "OPEN":
        raise CommerceError(
            "GROUP_LOCKED",
            f"Group order is {group.status}; items can no longer be modified",
            status_code=status.HTTP_409_CONFLICT,
        )
    item = next((i for i in group.items if i.id == item_id), None)
    if item is None:
        raise CommerceError(
            "ITEM_NOT_FOUND", "Group item not found", status_code=status.HTTP_404_NOT_FOUND
        )
    if item.user_id != user.id and group.host_user_id != user.id:
        raise CommerceError(
            "ITEM_OWNERSHIP_REQUIRED",
            "You can only remove your own items",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    db.delete(item)
    db.flush()
    remaining = [i for i in group.items if i.id != item_id]
    if not remaining:
        group.restaurant_id = None
        group.restaurant_name = None
    db.commit()
    return serialize_group(_load_group_for_member(db, user, group.id))


def leave_group_order(db: Session, user: User, group_id: uuid.UUID) -> None:
    """Allow a non-host participant to leave an OPEN group order, removing their items."""
    group = _load_group_for_member(db, user, group_id, for_update=True)
    if group.host_user_id == user.id:
        raise CommerceError(
            "HOST_CANNOT_LEAVE",
            "Host cannot leave the group; cancel the group order instead",
            status_code=status.HTTP_409_CONFLICT,
        )
    if group.status != "OPEN":
        raise CommerceError(
            "GROUP_LOCKED",
            f"Cannot leave group while status is {group.status}",
            status_code=status.HTTP_409_CONFLICT,
        )
    participant = next(p for p in group.participants if p.user_id == user.id)
    db.delete(participant)
    db.flush()
    remaining = [i for i in group.items if i.participant_id != participant.id]
    if not remaining:
        group.restaurant_id = None
        group.restaurant_name = None
    db.commit()


def lock_group_order(db: Session, user: User, group_id: uuid.UUID) -> GroupOrderOut:
    """Atomically lock an OPEN group order so the host can preview and check out."""
    group = _load_group_for_member(db, user, group_id, for_update=True)
    _require_host(group, user)
    if group.status != "OPEN":
        raise CommerceError(
            "INVALID_GROUP_TRANSITION",
            f"Cannot lock group from status {group.status}",
            status_code=status.HTTP_409_CONFLICT,
        )
    if not group.items:
        raise CommerceError(
            "EMPTY_GROUP_CART",
            "Cannot lock an empty group order",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    group.status = "LOCKED"
    db.commit()
    return serialize_group(_load_group_for_member(db, user, group.id))


def cancel_group_order(db: Session, user: User, group_id: uuid.UUID) -> GroupOrderOut:
    """Cancel an OPEN or LOCKED group order (host-only)."""
    group = _load_group_for_member(db, user, group_id, for_update=True)
    _require_host(group, user)
    if group.status not in {"OPEN", "LOCKED"}:
        raise CommerceError(
            "INVALID_GROUP_TRANSITION",
            f"Cannot cancel group in status {group.status}",
            status_code=status.HTTP_409_CONFLICT,
        )
    group.status = "CANCELLED"
    db.commit()
    return serialize_group(_load_group_for_member(db, user, group.id))


def _group_snapshot_hash(
    group: GroupOrder,
    items: list[tuple[Dish, int]],
    total_amount: int,
    address_snap: dict[str, object],
) -> str:
    payload = {
        "group_id": str(group.id),
        "restaurant_id": group.restaurant_id,
        "items": [
            {"dish_id": d.id, "qty": q, "unit_price": d.price}
            for d, q in sorted(items, key=lambda dq: dq[0].id)
        ],
        "total_amount": total_amount,
        "address_line": address_snap.get("address_line"),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def preview_group_checkout(
    db: Session,
    host_user: User,
    group_id: uuid.UUID,
    *,
    address_id: uuid.UUID | None = None,
) -> OrderPreviewOut:
    """Validate consolidated group items against live DB prices and create a confirmation ID."""
    group = _load_group_for_member(db, host_user, group_id, for_update=True)
    _require_host(group, host_user)
    if group.status != "LOCKED":
        raise CommerceError(
            "GROUP_MUST_BE_LOCKED",
            "Lock the group order before previewing checkout",
            status_code=status.HTTP_409_CONFLICT,
        )
    if not group.items or group.restaurant_id is None:
        raise CommerceError(
            "EMPTY_GROUP_CART",
            "Group order has no items",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    restaurant = db.scalar(select(Restaurant).where(Restaurant.id == group.restaurant_id))
    if restaurant is None:
        raise CommerceError(
            "RESTAURANT_NOT_FOUND", "Restaurant not found", status_code=status.HTTP_404_NOT_FOUND
        )
    check_restaurant_open(restaurant)

    dish_ids = [i.dish_id for i in group.items]
    dishes_by_id = {
        d.id: d for d in db.scalars(select(Dish).where(Dish.id.in_(dish_ids))).all()
    }
    validated: list[tuple[Dish, int]] = []
    total_amount = 0
    max_prep = 0
    for gi in group.items:
        dish = dishes_by_id.get(gi.dish_id)
        if dish is None:
            raise CommerceError(
                "DISH_NOT_FOUND",
                f"Dish {gi.dish_id} is no longer available",
                status_code=status.HTTP_409_CONFLICT,
            )
        if dish.price != gi.unit_price:
            raise CommerceError(
                "PRICE_CHANGED",
                f"Price of {dish.name} changed from ₹{gi.unit_price} to ₹{dish.price}. "
                "Please review before checkout.",
                status_code=status.HTTP_409_CONFLICT,
            )
        validated.append((dish, gi.quantity))
        total_amount += dish.price * gi.quantity
        max_prep = max(max_prep, dish.prep_minutes)

    assert host_user.profile is not None
    enforce_budget(total_amount, host_user.profile.default_budget)
    addr = _resolve_address(db, host_user, address_id)
    addr_snap: dict[str, object] = {
        "address_id": str(addr.id),
        "label": addr.label,
        "address_line": addr.address_line,
        "city": addr.city,
        "latitude": addr.latitude,
        "longitude": addr.longitude,
    }
    eta = calculate_eta_minutes(
        max_prep,
        restaurant.latitude,
        restaurant.longitude,
        addr.latitude,
        addr.longitude,
    )
    snap_hash = _group_snapshot_hash(group, validated, total_amount, addr_snap)
    now = datetime.now(UTC)
    conf = OrderConfirmation(
        user_id=host_user.id,
        cart_snapshot_hash=snap_hash,
        total_amount=total_amount,
        delivery_address_snapshot=addr_snap,
        expires_at=now + timedelta(minutes=CONFIRMATION_TTL_MINUTES),
    )
    db.add(conf)
    db.commit()
    db.refresh(conf)

    return OrderPreviewOut(
        confirmation_id=conf.id,
        expires_at=conf.expires_at,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        items=[
            OrderPreviewItemOut(
                dish_id=d.id,
                dish_name=d.name,
                unit_price=d.price,
                quantity=q,
                line_total=d.price * q,
            )
            for d, q in validated
        ],
        total_amount=total_amount,
        eta_minutes=eta,
        delivery_address_snapshot=addr_snap,
        diet_checked=host_user.profile.diet,
        allergens_checked=list(host_user.profile.allergens),
        requires_high_value_confirmation=total_amount > HIGH_VALUE_ORDER_THRESHOLD_INR,
        high_value_threshold_inr=HIGH_VALUE_ORDER_THRESHOLD_INR,
    )


def confirm_group_checkout(
    db: Session,
    host_user: User,
    group_id: uuid.UUID,
    *,
    confirmation_id: uuid.UUID,
    high_value_acknowledged: bool = False,
) -> Order:
    """Atomically consume confirmation and place a single host-funded Order for the group."""
    now = datetime.now(UTC)
    group = _load_group_for_member(db, host_user, group_id, for_update=True)
    _require_host(group, host_user)
    if group.status == "ORDERED":
        raise CommerceError(
            "GROUP_ALREADY_ORDERED",
            "This group order has already been checked out",
            status_code=status.HTTP_409_CONFLICT,
        )
    if group.status != "LOCKED":
        raise CommerceError(
            "GROUP_MUST_BE_LOCKED",
            "Group order must be locked before checkout",
            status_code=status.HTTP_409_CONFLICT,
        )

    conf = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.id == confirmation_id)
        .with_for_update()
    )
    if conf is None or conf.user_id != host_user.id:
        raise CommerceError(
            "CONFIRMATION_NOT_FOUND",
            "Order confirmation not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if conf.used_at is not None:
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "Order confirmation has already been used",
            status_code=status.HTTP_409_CONFLICT,
        )
    if conf.expires_at <= now:
        raise CommerceError(
            "CONFIRMATION_EXPIRED",
            "Order confirmation has expired",
            status_code=status.HTTP_409_CONFLICT,
        )

    restaurant = db.scalar(select(Restaurant).where(Restaurant.id == group.restaurant_id))
    assert restaurant is not None
    check_restaurant_open(restaurant)

    dishes_by_id = {
        d.id: d
        for d in db.scalars(
            select(Dish).where(Dish.id.in_([i.dish_id for i in group.items]))
        ).all()
    }
    validated = [(dishes_by_id[i.dish_id], i.quantity) for i in group.items]
    total_amount = sum(d.price * q for d, q in validated)
    max_prep = max(d.prep_minutes for d, _ in validated)
    addr_snap = conf.delivery_address_snapshot
    if _group_snapshot_hash(group, validated, total_amount, addr_snap) != conf.cart_snapshot_hash:
        raise CommerceError(
            "GROUP_SNAPSHOT_MISMATCH",
            "Group items or prices changed since preview; please preview again",
            status_code=status.HTTP_409_CONFLICT,
        )
    if total_amount > HIGH_VALUE_ORDER_THRESHOLD_INR and not high_value_acknowledged:
        raise CommerceError(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Orders above ₹{HIGH_VALUE_ORDER_THRESHOLD_INR} require explicit acknowledgement.",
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

    conf.used_at = now
    order = Order(
        user_id=host_user.id,
        restaurant_id=restaurant.id,
        restaurant_name=restaurant.name,
        address_id=addr_uuid,
        delivery_address_snapshot=addr_snap,
        status=ORDER_STATUS_PLACED,
        total_amount=total_amount,
        eta_minutes=eta,
        status_updated_at=now,
        items=[
            OrderItem(
                dish_id=d.id,
                dish_name=d.name,
                unit_price=d.price,
                quantity=q,
            )
            for d, q in validated
        ],
    )
    db.add(order)
    db.flush()
    group.status = "ORDERED"
    group.final_order_id = order.id
    record_order_preferences(db, order)
    db.commit()
    loaded = (
        db.scalar(select(Order).options(selectinload(Order.items)).where(Order.id == order.id))
        or order
    )
    order_event_bus.publish_order_status(loaded)
    return loaded
