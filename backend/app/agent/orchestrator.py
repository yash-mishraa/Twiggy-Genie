import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.orm import Session

from app.agent.config import MAX_TOOL_ROUNDS
from app.agent.guardrails import ConfirmationState, is_high_value_acknowledgement
from app.agent.prompts import build_system_prompt
from app.agent.provider import LLMConfigurationError, LLMProvider, LLMProviderError
from app.agent.schemas import SSEEventType
from app.agent.state import (
    append_message,
    build_state_summary,
    get_or_create_conversation,
    load_llm_history,
)
from app.agent.tools import AGENT_TOOL_DEFINITIONS, describe_tool_call, execute_agent_tool
from app.models.user import User

logger = logging.getLogger("twiggy.agent")


def format_sse(event: SSEEventType, data: dict[str, Any]) -> str:
    """Format a Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _log_turn_event(
    *,
    correlation_id: str,
    conversation_id: uuid.UUID,
    tool_rounds: int,
    llm_latency_ms: float,
    tool_latency_ms: float,
    total_ms: float,
    outcome: str,
) -> None:
    """Emit structured observability metrics without logging PII, tokens, or addresses."""
    logger.info(
        json.dumps(
            {
                "event": "agent_turn",
                "correlation_id": correlation_id,
                "conversation_id": str(conversation_id),
                "tool_rounds": tool_rounds,
                "llm_latency_ms": round(llm_latency_ms, 2),
                "tool_latency_ms": round(tool_latency_ms, 2),
                "request_duration_ms": round(total_ms, 2),
                "outcome": outcome,
            }
        )
    )


async def run_agent_turn(
    *,
    db: Session,
    user: User,
    provider: LLMProvider,
    message: str,
    conversation_id: uuid.UUID | None = None,
    correlation_id: str | None = None,
) -> AsyncIterator[str]:
    """Execute one conversational turn, streaming SSE events and persisting traces."""
    req_start = time.monotonic()
    corr_id = correlation_id or str(uuid.uuid4())
    conv = get_or_create_conversation(db, user, conversation_id, message, for_update=True)

    # Server-owned high-value acknowledgement transition before LLM runs.
    if (
        conv.state_json.get("confirmation_state") == ConfirmationState.PREVIEW_PENDING
        and conv.state_json.get("pending_high_value")
        and is_high_value_acknowledgement(message)
    ):
        conv.state_json = {
            **conv.state_json,
            "confirmation_state": ConfirmationState.HIGH_VALUE_ACKNOWLEDGED,
        }

    append_message(db, conv, role="user", content=message)
    db.commit()

    yield format_sse(
        "message_start", {"conversation_id": str(conv.id), "correlation_id": corr_id}
    )

    state_summary = build_state_summary(db, user, conv)
    system_prompt = build_system_prompt(user, state_summary)
    llm_messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        *load_llm_history(conv),
    ]

    collected_text: list[str] = []
    recorded_tool_calls: list[dict[str, Any]] = []
    recorded_tool_results: list[dict[str, Any]] = []
    llm_latency_ms = 0.0
    tool_latency_ms = 0.0
    tool_rounds = 0

    try:
        for _round in range(MAX_TOOL_ROUNDS):
            round_text: list[str] = []
            round_calls = []

            llm_t0 = time.monotonic()
            async for chunk in provider.stream_chat(llm_messages, AGENT_TOOL_DEFINITIONS):
                if chunk.text_delta:
                    round_text.append(chunk.text_delta)
                    collected_text.append(chunk.text_delta)
                    yield format_sse("token", {"text": chunk.text_delta})
                if chunk.tool_calls:
                    round_calls.extend(chunk.tool_calls)
            llm_latency_ms += (time.monotonic() - llm_t0) * 1000.0

            if not round_calls:
                break

            tool_rounds += 1
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": "".join(round_text) or None,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": tc.arguments},
                    }
                    for tc in round_calls
                ],
            }
            llm_messages.append(assistant_msg)

            for tc in round_calls:
                parsed_args: dict[str, Any]
                parse_error: str | None = None
                try:
                    raw_parsed = json.loads(tc.arguments) if tc.arguments else {}
                    if not isinstance(raw_parsed, dict):
                        parsed_args = {}
                        parse_error = "Tool arguments must be a JSON object."
                    else:
                        parsed_args = raw_parsed
                except json.JSONDecodeError:
                    parsed_args = {}
                    parse_error = "Malformed JSON in tool arguments."

                desc = describe_tool_call(tc.name, parsed_args)
                yield format_sse(
                    "tool_call_start",
                    {"id": tc.id, "name": tc.name, "arguments": parsed_args, "description": desc},
                )
                recorded_tool_calls.append({"id": tc.id, "name": tc.name, "arguments": parsed_args})

                tool_t0 = time.monotonic()
                if parse_error is not None:
                    result: dict[str, Any] = {
                        "error": {"code": "INVALID_TOOL_ARGUMENTS", "message": parse_error}
                    }
                else:
                    result = execute_agent_tool(
                        tc.name,
                        parsed_args,
                        db=db,
                        user=user,
                        latest_user_message=message,
                        conv_state=conv.state_json,
                    )
                tool_latency_ms += (time.monotonic() - tool_t0) * 1000.0

                recorded_tool_results.append({"id": tc.id, "name": tc.name, "result": result})
                yield format_sse(
                    "tool_call_result",
                    {"id": tc.id, "name": tc.name, "result": result},
                )

                if "error" not in result:
                    if tc.name == "add_to_cart":
                        conv.state_json = {
                            **conv.state_json,
                            "confirmation_state": ConfirmationState.INVALIDATED
                            if conv.state_json.get("pending_confirmation_id")
                            else ConfirmationState.NONE,
                            "pending_confirmation_id": None,
                            "pending_high_value": False,
                        }
                        yield format_sse("cart_updated", result)
                    elif tc.name == "preview_order":
                        conv.state_json = {
                            **conv.state_json,
                            "confirmation_state": ConfirmationState.PREVIEW_PENDING,
                            "pending_confirmation_id": result.get("confirmation_id"),
                            "pending_high_value": result.get("requires_high_value_confirmation"),
                        }
                        yield format_sse("order_preview", result)
                    elif tc.name == "place_order":
                        conv.state_json = {
                            **conv.state_json,
                            "confirmation_state": ConfirmationState.COMPLETED,
                            "pending_confirmation_id": None,
                            "pending_high_value": False,
                        }
                        yield format_sse("order_placed", result)
                        yield format_sse("cart_updated", {"items": [], "total_amount": 0})
                elif result["error"].get("code") == "CONFIRMATION_EXPIRED":
                    conv.state_json = {
                        **conv.state_json,
                        "confirmation_state": ConfirmationState.EXPIRED,
                        "pending_confirmation_id": None,
                        "pending_high_value": False,
                    }
                elif result["error"].get("code") == "CONFIRMATION_INVALIDATED":
                    conv.state_json = {
                        **conv.state_json,
                        "confirmation_state": ConfirmationState.INVALIDATED,
                        "pending_confirmation_id": None,
                        "pending_high_value": False,
                    }

                llm_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": json.dumps(result),
                    }
                )
        else:
            yield format_sse(
                "error",
                {"code": "TOOL_LIMIT_EXCEEDED", "message": "Reached maximum tool-call steps."},
            )

        final_text = "".join(collected_text).strip()
        if "?" in final_text and not recorded_tool_calls:
            yield format_sse("clarification_required", {"question": final_text})

        append_message(
            db,
            conv,
            role="assistant",
            content=final_text,
            tool_calls=recorded_tool_calls or None,
            tool_results=recorded_tool_results or None,
        )
        db.commit()
        _log_turn_event(
            correlation_id=corr_id,
            conversation_id=conv.id,
            tool_rounds=tool_rounds,
            llm_latency_ms=llm_latency_ms,
            tool_latency_ms=tool_latency_ms,
            total_ms=(time.monotonic() - req_start) * 1000.0,
            outcome="ok",
        )
        yield format_sse(
            "message_complete",
            {"conversation_id": str(conv.id), "content": final_text},
        )
    except (LLMConfigurationError, LLMProviderError) as exc:
        _log_turn_event(
            correlation_id=corr_id,
            conversation_id=conv.id,
            tool_rounds=tool_rounds,
            llm_latency_ms=llm_latency_ms,
            tool_latency_ms=tool_latency_ms,
            total_ms=(time.monotonic() - req_start) * 1000.0,
            outcome="llm_error",
        )
        yield format_sse("error", {"code": "LLM_ERROR", "message": str(exc)})
    except Exception:
        logger.exception("Unhandled error in agent turn")
        _log_turn_event(
            correlation_id=corr_id,
            conversation_id=conv.id,
            tool_rounds=tool_rounds,
            llm_latency_ms=llm_latency_ms,
            tool_latency_ms=tool_latency_ms,
            total_ms=(time.monotonic() - req_start) * 1000.0,
            outcome="internal_error",
        )
        yield format_sse(
            "error",
            {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred while processing your request.",
            },
        )
