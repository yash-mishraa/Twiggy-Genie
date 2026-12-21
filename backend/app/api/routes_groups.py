import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import OrderOut, OrderPreviewOut
from app.schemas.group_order import (
    GroupConfirmRequest,
    GroupCreateRequest,
    GroupItemRequest,
    GroupJoinRequest,
    GroupOrderOut,
    GroupPreviewRequest,
)
from app.services.group_order_service import (
    add_group_item,
    cancel_group_order,
    confirm_group_checkout,
    create_group_order,
    get_group_order,
    join_group_order,
    leave_group_order,
    list_user_groups,
    lock_group_order,
    preview_group_checkout,
    remove_group_item,
)

router = APIRouter(prefix="/api/groups", tags=["groups"])


@router.get("", response_model=list[GroupOrderOut])
def get_my_groups(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[GroupOrderOut]:
    """List group orders the authenticated user participates in."""
    return list_user_groups(db, user)


@router.post("", response_model=GroupOrderOut, status_code=status.HTTP_201_CREATED)
def create_group(
    payload: GroupCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupOrderOut:
    """Create a new OPEN group order hosted by the authenticated user."""
    return create_group_order(
        db, user, title=payload.title, display_name=payload.display_name
    )


@router.post("/join", response_model=GroupOrderOut)
def join_group(
    payload: GroupJoinRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupOrderOut:
    """Join an OPEN group order using an invitation join code."""
    return join_group_order(
        db, user, join_code=payload.join_code, display_name=payload.display_name
    )


@router.get("/{group_id}", response_model=GroupOrderOut)
def get_group(
    group_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupOrderOut:
    """Inspect a group order (participants only)."""
    return get_group_order(db, user, group_id)


@router.post("/{group_id}/items", response_model=GroupOrderOut)
def add_item_to_group(
    group_id: uuid.UUID,
    payload: GroupItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupOrderOut:
    """Add a dish to the caller's portion of an OPEN group order."""
    return add_group_item(
        db,
        user,
        group_id,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        special_instructions=payload.special_instructions,
    )


@router.delete("/{group_id}/items/{item_id}", response_model=GroupOrderOut)
def delete_item_from_group(
    group_id: uuid.UUID,
    item_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupOrderOut:
    """Remove an item from an OPEN group order (owner or host)."""
    return remove_group_item(db, user, group_id, item_id)


@router.post("/{group_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave_group(
    group_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Leave an OPEN group order (non-host participants)."""
    leave_group_order(db, user, group_id)


@router.post("/{group_id}/lock", response_model=GroupOrderOut)
def lock_group(
    group_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupOrderOut:
    """Lock an OPEN group order for host checkout."""
    return lock_group_order(db, user, group_id)


@router.post("/{group_id}/cancel", response_model=GroupOrderOut)
def cancel_group(
    group_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GroupOrderOut:
    """Cancel an OPEN or LOCKED group order (host-only)."""
    return cancel_group_order(db, user, group_id)


@router.post("/{group_id}/preview", response_model=OrderPreviewOut)
def preview_group(
    group_id: uuid.UUID,
    payload: GroupPreviewRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderPreviewOut:
    """Preview and generate a confirmation ID for a locked group order (host-only)."""
    return preview_group_checkout(
        db,
        user,
        group_id,
        address_id=payload.address_id if payload else None,
    )


@router.post("/{group_id}/confirm", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def confirm_group(
    group_id: uuid.UUID,
    payload: GroupConfirmRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OrderOut:
    """Confirm and place the single host-funded order for a locked group."""
    order = confirm_group_checkout(
        db,
        user,
        group_id,
        confirmation_id=payload.confirmation_id,
        high_value_acknowledged=payload.high_value_acknowledged,
    )
    return OrderOut.model_validate(order)
