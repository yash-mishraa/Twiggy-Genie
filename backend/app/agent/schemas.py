import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SSEEventType = Literal[
    "message_start",
    "token",
    "tool_call_start",
    "tool_call_result",
    "clarification_required",
    "cart_updated",
    "order_preview",
    "order_placed",
    "error",
    "message_complete",
]


class ChatRequest(BaseModel):
    """Request payload for POST /api/agent/chat."""

    conversation_id: uuid.UUID | None = None
    message: str = Field(min_length=1, max_length=4000)


class MessageOut(BaseModel):
    """Serialized conversation message."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    tool_calls_json: list[dict[str, Any]] | None = None
    tool_results_json: list[dict[str, Any]] | None = None
    created_at: datetime


class ConversationOut(BaseModel):
    """Serialized conversation summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    state_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ConversationDetailOut(ConversationOut):
    """Conversation with persisted message history."""

    messages: list[MessageOut]


class LLMToolCall(BaseModel):
    """Normalized tool call emitted by an LLM provider."""

    id: str
    name: str
    arguments: str


class LLMStreamChunk(BaseModel):
    """Normalized streaming chunk from an LLM provider."""

    text_delta: str = ""
    tool_calls: list[LLMToolCall] = Field(default_factory=list)
    finish_reason: str | None = None
