import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.agent.orchestrator import run_agent_turn
from app.agent.provider import LLMProvider, OpenAICompatibleProvider
from app.agent.schemas import ChatRequest, ConversationDetailOut, ConversationOut
from app.agent.state import (
    delete_user_conversation,
    get_user_conversation,
    list_user_conversations,
)
from app.api.deps import get_current_user
from app.core.config import settings
from app.core.logging import correlation_id_var
from app.core.security import SlidingWindowRateLimiter
from app.db.session import get_db
from app.models.user import User

router = APIRouter(prefix="/api/agent", tags=["agent"])
_chat_limiter = SlidingWindowRateLimiter(max_requests=settings.chat_rate_limit_per_minute)


def get_llm_provider() -> LLMProvider:
    """FastAPI dependency returning the configured OpenAI-compatible provider."""
    return OpenAICompatibleProvider()


@router.post("/chat")
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    provider: LLMProvider = Depends(get_llm_provider),
) -> StreamingResponse:
    """Stream a conversational ordering turn with real tool traces via SSE."""
    if not _chat_limiter.allow(str(user.id)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Chat rate limit exceeded",
        )
    # Eagerly validate conversation ownership before opening the SSE stream.
    if payload.conversation_id is not None:
        get_user_conversation(db, user, payload.conversation_id)

    return StreamingResponse(
        run_agent_turn(
            db=db,
            user=user,
            provider=provider,
            message=payload.message,
            conversation_id=payload.conversation_id,
            correlation_id=correlation_id_var.get(),
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationOut]:
    """List conversations owned by the authenticated user."""
    return [ConversationOut.model_validate(c) for c in list_user_conversations(db, user)]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailOut:
    """Fetch a single conversation and its persisted messages/tool traces."""
    return ConversationDetailOut.model_validate(get_user_conversation(db, user, conversation_id))


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a conversation owned by the authenticated user."""
    delete_user_conversation(db, user, conversation_id)
