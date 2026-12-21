import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class UserPreferenceMemory(Base):
    """Structured, user-isolated preference memory derived from past eligible orders."""

    __tablename__ = "user_preference_memories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    cuisine_scores: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict, nullable=False)
    dish_scores: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict, nullable=False)
    restaurant_scores: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict, nullable=False)
    spice_scores: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict, nullable=False)
    veg_preference: Mapped[str | None] = mapped_column(String(20), nullable=True)
    avg_spend: Mapped[float | None] = mapped_column(Float, nullable=True)
    order_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    explicit_likes: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    explicit_dislikes: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    last_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
