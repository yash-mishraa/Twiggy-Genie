import uuid
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agent.config import MAX_HISTORY_MESSAGES
from app.commerce.errors import CommerceError
from app.models.conversation import Conversation, ConversationMessage
from app.models.user import User
from app.services.cart_service import get_cart


def get_or_create_conversation(
    db: Session,
    user: User,
    conversation_id: uuid.UUID | None,
    first_message: str,
) -> Conversation:
    """Load an owned conversation or create a new one."""
    if conversation_id is not None:
        conv = db.scalar(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.id == conversation_id, Conversation.user_id == user.id)
        )
        if conv is None:
            raise CommerceError(
                "CONVERSATION_NOT_FOUND",
                "Conversation not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return conv

    title = first_message.strip()[:80] or "New Order"
    conv = Conversation(user_id=user.id, title=title, state_json={})
    db.add(conv)
    db.flush()
    return conv


def build_state_summary(db: Session, user: User, conv: Conversation) -> str:
    """Build a compact ordering context summary for the system prompt."""
    cart = get_cart(db, user)
    cart_summary = (
        "Empty"
        if not cart.items
        else (
            f"{cart.restaurant_name} ({cart.restaurant_id}): "
            + ", ".join(f"{i.quantity}x {i.dish_name} [{i.dish_id}]" for i in cart.items)
            + f" | Total ₹{cart.total_amount}"
        )
    )
    pending_cid = conv.state_json.get("pending_confirmation_id")
    pending_hv = conv.state_json.get("pending_high_value")
    return (
        f"- Active cart: {cart_summary}\n"
        f"- Pending confirmation_id: {pending_cid or 'none'}\n"
        f"- Pending high-value (>₹2000) ack: {bool(pending_hv)}"
    )


def load_llm_history(conv: Conversation) -> list[dict[str, Any]]:
    """Convert recent persisted messages into bounded OpenAI chat history."""
    recent = conv.messages[-MAX_HISTORY_MESSAGES:]
    history: list[dict[str, Any]] = []
    for msg in recent:
        if msg.role in ("user", "assistant"):
            history.append({"role": msg.role, "content": msg.content})
    return history


def append_message(
    db: Session,
    conv: Conversation,
    *,
    role: str,
    content: str,
    tool_calls: list[dict[str, Any]] | None = None,
    tool_results: list[dict[str, Any]] | None = None,
) -> ConversationMessage:
    """Persist a conversation message with optional tool traces."""
    msg = ConversationMessage(
        conversation_id=conv.id,
        role=role,
        content=content,
        tool_calls_json=tool_calls,
        tool_results_json=tool_results,
    )
    db.add(msg)
    return msg


def list_user_conversations(db: Session, user: User) -> list[Conversation]:
    """List conversations owned by the authenticated user."""
    return list(
        db.scalars(
            select(Conversation)
            .where(Conversation.user_id == user.id)
            .order_by(Conversation.updated_at.desc())
        ).all()
    )


def get_user_conversation(
    db: Session, user: User, conversation_id: uuid.UUID
) -> Conversation:
    """Fetch a single conversation with messages, enforcing user ownership."""
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.id == conversation_id, Conversation.user_id == user.id)
    )
    if conv is None:
        raise CommerceError(
            "CONVERSATION_NOT_FOUND",
            "Conversation not found",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return conv


def delete_user_conversation(
    db: Session, user: User, conversation_id: uuid.UUID
) -> None:
    """Delete a conversation owned by the authenticated user."""
    conv = get_user_conversation(db, user, conversation_id)
    db.delete(conv)
    db.commit()
