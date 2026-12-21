import json
import uuid
from typing import Any

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.agent.config import MAX_HISTORY_MESSAGES
from app.agent.guardrails import ConfirmationState
from app.commerce.errors import CommerceError
from app.models.conversation import Conversation, ConversationMessage
from app.models.user import User
from app.services.cart_service import get_cart
from app.services.context_service import build_time_weather_context
from app.services.preference_service import (
    format_preference_context,
    get_or_create_preference_memory,
)


def get_or_create_conversation(
    db: Session,
    user: User,
    conversation_id: uuid.UUID | None,
    first_message: str,
    *,
    for_update: bool = False,
) -> Conversation:
    """Load an owned conversation (optionally row-locked) or create a new one."""
    if conversation_id is not None:
        stmt = (
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.id == conversation_id, Conversation.user_id == user.id)
        )
        if for_update:
            stmt = stmt.with_for_update()
        conv = db.scalar(stmt)
        if conv is None:
            raise CommerceError(
                "CONVERSATION_NOT_FOUND",
                "Conversation not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return conv

    title = first_message.strip()[:80] or "New Order"
    conv = Conversation(
        user_id=user.id,
        title=title,
        state_json={"confirmation_state": ConfirmationState.NONE},
    )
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
    conf_state = conv.state_json.get("confirmation_state", ConfirmationState.NONE)
    pending_cid = conv.state_json.get("pending_confirmation_id")
    pending_hv = conv.state_json.get("pending_high_value")
    default_addr = (
        next((a for a in user.addresses if a.is_default), None)
        or (user.addresses[0] if user.addresses else None)
    )
    default_city = default_addr.city if default_addr else "Bengaluru"
    time_weather = build_time_weather_context(
        default_city,
        default_addr.latitude if default_addr else None,
        default_addr.longitude if default_addr else None,
    )
    pref_mem = get_or_create_preference_memory(db, user)
    pref_summary = format_preference_context(pref_mem)
    return (
        f"- Delivery city: {default_city}\n"
        f"{time_weather}\n"
        f"- Active cart: {cart_summary}\n"
        f"- Preference memory (soft hints only): {pref_summary}\n"
        f"- Confirmation state: {conf_state}\n"
        f"- Pending confirmation_id: {pending_cid or 'none'}\n"
        f"- Pending high-value (>₹2000): {bool(pending_hv)}"
    )


def load_llm_history(
    conv: Conversation,
    *,
    max_messages: int = MAX_HISTORY_MESSAGES,
) -> list[dict[str, Any]]:
    """Reconstruct bounded OpenAI-compatible message history including tool calls and results.

    Ensures truncated windows never emit orphaned tool results or incomplete tool-call sequences.
    """
    expanded: list[dict[str, Any]] = []
    for msg in conv.messages:
        if msg.role == "user":
            expanded.append({"role": "user", "content": msg.content})
        elif msg.role == "assistant":
            tool_calls = msg.tool_calls_json or []
            tool_results = msg.tool_results_json or []
            if tool_calls and len(tool_calls) == len(tool_results):
                expanded.append(
                    {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": str(tc["id"]),
                                "type": "function",
                                "function": {
                                    "name": str(tc["name"]),
                                    "arguments": json.dumps(tc.get("arguments", {})),
                                },
                            }
                            for tc in tool_calls
                        ],
                    }
                )
                for tr in tool_results:
                    expanded.append(
                        {
                            "role": "tool",
                            "tool_call_id": str(tr["id"]),
                            "content": json.dumps(tr.get("result", {})),
                        }
                    )
            if msg.content:
                expanded.append({"role": "assistant", "content": msg.content})

    if len(expanded) <= max_messages:
        return expanded

    sliced = expanded[-max_messages:]
    # Drop any leading non-user messages so we never start with orphaned tool results or calls.
    while sliced and sliced[0]["role"] != "user":
        sliced.pop(0)
    return sliced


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
    conv.messages.append(msg)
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
