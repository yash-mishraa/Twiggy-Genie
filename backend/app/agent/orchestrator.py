import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.orm import Session

from app.agent.config import MAX_TOOL_ROUNDS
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


def format_sse(event: SSEEventType, data: dict[str, Any]) -> str:
    """Format a Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def run_agent_turn(
    *,
    db: Session,
    user: User,
    provider: LLMProvider,
    message: str,
    conversation_id: uuid.UUID | None = None,
) -> AsyncIterator[str]:
    """Execute one conversational turn, streaming SSE events and persisting traces."""
    conv = get_or_create_conversation(db, user, conversation_id, message)
    append_message(db, conv, role="user", content=message)
    db.commit()

    yield format_sse("message_start", {"conversation_id": str(conv.id)})

    state_summary = build_state_summary(db, user, conv)
    system_prompt = build_system_prompt(user, state_summary)
    llm_messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        *load_llm_history(conv),
    ]

    collected_text: list[str] = []
    recorded_tool_calls: list[dict[str, Any]] = []
    recorded_tool_results: list[dict[str, Any]] = []

    try:
        for _round in range(MAX_TOOL_ROUNDS):
            round_text: list[str] = []
            round_calls = []

            async for chunk in provider.stream_chat(llm_messages, AGENT_TOOL_DEFINITIONS):
                if chunk.text_delta:
                    round_text.append(chunk.text_delta)
                    collected_text.append(chunk.text_delta)
                    yield format_sse("token", {"text": chunk.text_delta})
                if chunk.tool_calls:
                    round_calls.extend(chunk.tool_calls)

            if not round_calls:
                break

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
                try:
                    parsed_args = json.loads(tc.arguments) if tc.arguments else {}
                except json.JSONDecodeError:
                    parsed_args = {}

                desc = describe_tool_call(tc.name, parsed_args)
                yield format_sse(
                    "tool_call_start",
                    {"id": tc.id, "name": tc.name, "arguments": parsed_args, "description": desc},
                )
                recorded_tool_calls.append({"id": tc.id, "name": tc.name, "arguments": parsed_args})

                result = execute_agent_tool(
                    tc.name,
                    parsed_args,
                    db=db,
                    user=user,
                    latest_user_message=message,
                )
                recorded_tool_results.append({"id": tc.id, "name": tc.name, "result": result})
                yield format_sse(
                    "tool_call_result",
                    {"id": tc.id, "name": tc.name, "result": result},
                )

                # Emit domain UI state events for real-time cart/preview/order panels
                if "error" not in result:
                    if tc.name == "add_to_cart":
                        conv.state_json = {
                            **conv.state_json,
                            "pending_confirmation_id": None,
                            "pending_high_value": False,
                        }
                        yield format_sse("cart_updated", result)
                    elif tc.name == "preview_order":
                        conv.state_json = {
                            **conv.state_json,
                            "pending_confirmation_id": result.get("confirmation_id"),
                            "pending_high_value": result.get("requires_high_value_confirmation"),
                        }
                        yield format_sse("order_preview", result)
                    elif tc.name == "place_order":
                        conv.state_json = {
                            **conv.state_json,
                            "pending_confirmation_id": None,
                            "pending_high_value": False,
                        }
                        yield format_sse("order_placed", result)
                        yield format_sse("cart_updated", {"items": [], "total_amount": 0})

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
        yield format_sse(
            "message_complete",
            {"conversation_id": str(conv.id), "content": final_text},
        )
    except (LLMConfigurationError, LLMProviderError) as exc:
        yield format_sse("error", {"code": "LLM_ERROR", "message": str(exc)})
        yield format_sse("message_complete", {"conversation_id": str(conv.id), "content": ""})
    except Exception:
        yield format_sse(
            "error",
            {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred while processing your request.",
            },
        )
        yield format_sse("message_complete", {"conversation_id": str(conv.id), "content": ""})
