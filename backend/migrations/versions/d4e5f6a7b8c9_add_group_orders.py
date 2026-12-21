"""add group orders

Revision ID: d4e5f6a7b8c9
Revises: c3b4d2e1f9a0
Create Date: 2026-12-21 17:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "d4e5f6a7b8c9"
down_revision: Union[str, Sequence[str], None] = "c3b4d2e1f9a0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create group_orders, group_participants, and group_order_items tables."""
    op.create_table(
        "group_orders",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("host_user_id", sa.UUID(), nullable=False),
        sa.Column("join_code", sa.String(length=24), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("restaurant_id", sa.String(length=16), nullable=True),
        sa.Column("restaurant_name", sa.String(length=160), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("final_order_id", sa.UUID(), nullable=True),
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
        sa.ForeignKeyConstraint(["final_order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["host_user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("join_code"),
    )
    op.create_index(op.f("ix_group_orders_host_user_id"), "group_orders", ["host_user_id"])
    op.create_index(op.f("ix_group_orders_join_code"), "group_orders", ["join_code"], unique=True)

    op.create_table(
        "group_participants",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["group_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "user_id", name="uq_group_participant_user"),
    )
    op.create_index(
        op.f("ix_group_participants_group_id"), "group_participants", ["group_id"]
    )
    op.create_index(op.f("ix_group_participants_user_id"), "group_participants", ["user_id"])

    op.create_table(
        "group_order_items",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("group_id", sa.UUID(), nullable=False),
        sa.Column("participant_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("dish_id", sa.String(length=16), nullable=False),
        sa.Column("dish_name", sa.String(length=160), nullable=False),
        sa.Column("unit_price", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("special_instructions", sa.String(length=200), nullable=True),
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
        sa.ForeignKeyConstraint(["dish_id"], ["dishes.id"]),
        sa.ForeignKeyConstraint(["group_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["participant_id"], ["group_participants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_group_order_items_group_id"), "group_order_items", ["group_id"])
    op.create_index(
        op.f("ix_group_order_items_participant_id"), "group_order_items", ["participant_id"]
    )
    op.create_index(op.f("ix_group_order_items_user_id"), "group_order_items", ["user_id"])


def downgrade() -> None:
    """Drop group ordering tables."""
    op.drop_index(op.f("ix_group_order_items_user_id"), table_name="group_order_items")
    op.drop_index(op.f("ix_group_order_items_participant_id"), table_name="group_order_items")
    op.drop_index(op.f("ix_group_order_items_group_id"), table_name="group_order_items")
    op.drop_table("group_order_items")
    op.drop_index(op.f("ix_group_participants_user_id"), table_name="group_participants")
    op.drop_index(op.f("ix_group_participants_group_id"), table_name="group_participants")
    op.drop_table("group_participants")
    op.drop_index(op.f("ix_group_orders_join_code"), table_name="group_orders")
    op.drop_index(op.f("ix_group_orders_host_user_id"), table_name="group_orders")
    op.drop_table("group_orders")
