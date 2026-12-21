"""add preference memory

Revision ID: c3b4d2e1f9a0
Revises: 88faddec8b9c
Create Date: 2026-12-21 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "c3b4d2e1f9a0"
down_revision: Union[str, Sequence[str], None] = "88faddec8b9c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create user_preference_memories table."""
    op.create_table(
        "user_preference_memories",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("cuisine_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("dish_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("restaurant_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("spice_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("veg_preference", sa.String(length=20), nullable=True),
        sa.Column("avg_spend", sa.Float(), nullable=True),
        sa.Column("order_count", sa.Integer(), nullable=False),
        sa.Column("explicit_likes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("explicit_dislikes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("last_order_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index(
        op.f("ix_user_preference_memories_user_id"),
        "user_preference_memories",
        ["user_id"],
        unique=True,
    )


def downgrade() -> None:
    """Drop user_preference_memories table."""
    op.drop_index(
        op.f("ix_user_preference_memories_user_id"),
        table_name="user_preference_memories",
    )
    op.drop_table("user_preference_memories")
