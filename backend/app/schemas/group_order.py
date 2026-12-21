import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class GroupCreateRequest(BaseModel):
    """Create a new shared group order."""

    title: str = Field(default="Group Order", min_length=1, max_length=120)
    display_name: str = Field(default="Host", min_length=1, max_length=80)


class GroupJoinRequest(BaseModel):
    """Join a group order using an unguessable invitation join code."""

    join_code: str = Field(min_length=4, max_length=24)
    display_name: str = Field(default="Guest", min_length=1, max_length=80)


class GroupItemRequest(BaseModel):
    """Add or update a participant's dish in a group order."""

    dish_id: str = Field(min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)
    special_instructions: str | None = Field(default=None, max_length=200)


class GroupPreviewRequest(BaseModel):
    """Host preview request for a locked group order."""

    address_id: uuid.UUID | None = None


class GroupConfirmRequest(BaseModel):
    """Host confirmation request to place a single host-funded group order."""

    confirmation_id: uuid.UUID
    high_value_acknowledged: bool = False


class GroupParticipantOut(BaseModel):
    """Group participant summary with informational subtotal."""

    id: uuid.UUID
    user_id: uuid.UUID
    display_name: str
    role: str
    subtotal: int


class GroupItemOut(BaseModel):
    """Line item contributed by a participant."""

    id: uuid.UUID
    participant_id: uuid.UUID
    user_id: uuid.UUID
    participant_name: str
    dish_id: str
    dish_name: str
    unit_price: int
    quantity: int
    line_total: int
    special_instructions: str | None


class GroupOrderOut(BaseModel):
    """Consolidated group order state."""

    id: uuid.UUID
    host_user_id: uuid.UUID
    join_code: str
    title: str
    restaurant_id: str | None
    restaurant_name: str | None
    status: str
    expires_at: datetime
    final_order_id: uuid.UUID | None
    participants: list[GroupParticipantOut]
    items: list[GroupItemOut]
    subtotal: int
    delivery_fee: int
    taxes: int
    discount: int
    total_amount: int
    host_funded: bool = True
