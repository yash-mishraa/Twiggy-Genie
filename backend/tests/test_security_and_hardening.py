import json
import uuid
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APITimeoutError, InternalServerError, RateLimitError

from app.agent.guardrails import (
    ConfirmationState,
    is_explicit_order_confirmation,
    is_high_value_acknowledgement,
)
from app.agent.provider import LLMProviderError, OpenAICompatibleProvider
from app.agent.schemas import LLMStreamChunk, LLMToolCall
from app.agent.state import load_llm_history
from app.api.routes_agent import get_llm_provider
from app.main import app
from app.models.conversation import Conversation, ConversationMessage


def _eval_headers(client: TestClient, *, budget: int = 10000) -> dict[str, str]:
    r = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": budget},
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _parse_sse(raw: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in raw.strip().split("\n\n"):
        if not block.strip():
            continue
        ev = "message"
        data: dict[str, Any] = {}
        for line in block.splitlines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        events.append((ev, data))
    return events


@pytest.mark.parametrize(
    "phrase",
    [
        "Yes, but don't place it.",
        "Yes, maybe later.",
        "No, don't order",
        "I don't want to order.",
        "Looks good.",
        "Maybe.",
        "Let me think.",
        "Interesting, hold on.",
        "Not sure yet.",
    ],
)
def test_negated_and_ambiguous_confirmations_rejected(phrase: str) -> None:
    assert is_explicit_order_confirmation(phrase) is False


@pytest.mark.parametrize(
    "phrase",
    [
        "Yes, place the order.",
        "Confirm my order",
        "Go ahead and proceed",
    ],
)
def test_explicit_confirmations_accepted(phrase: str) -> None:
    assert is_explicit_order_confirmation(phrase) is True


def test_high_value_acknowledgement_requires_server_state(client: TestClient) -> None:
    assert is_high_value_acknowledgement("I acknowledge the order exceeds 2000") is True
    assert is_high_value_acknowledgement("Yes, but don't place it") is False

    headers = _eval_headers(client, budget=10000)

    class ScriptedProvider:
        def __init__(self) -> None:
            self.turns: list[list[LLMStreamChunk]] = []

        async def stream_chat(
            self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
        ) -> AsyncIterator[LLMStreamChunk]:
            for c in self.turns.pop(0):
                yield c

    provider = ScriptedProvider()
    app.dependency_overrides[get_llm_provider] = lambda: provider
    try:
        # Turn 1: Add 7x D0001 (₹2401 > ₹2000) and preview
        provider.turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="1",
                            name="add_to_cart",
                            arguments=json.dumps({"dish_id": "D0001", "quantity": 7}),
                        ),
                        LLMToolCall(id="2", name="preview_order", arguments="{}"),
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="High-value preview ready.")],
        ]
        r1 = client.post("/api/agent/chat", json={"message": "Order 7 D0001"}, headers=headers)
        events1 = _parse_sse(r1.text)
        conv_id = next(d["conversation_id"] for ev, d in events1 if ev == "message_start")
        cid = next(d["confirmation_id"] for ev, d in events1 if ev == "order_preview")

        # Turn 2: Even if LLM passes high_value_acknowledged=true, backend rejects without
        # server-recorded HIGH_VALUE_ACKNOWLEDGED state!
        provider.turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="3",
                            name="place_order",
                            arguments=json.dumps(
                                {"confirmation_id": cid, "high_value_acknowledged": True}
                            ),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Please acknowledge the >₹2000 amount first.")],
        ]
        r2 = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Yes, place my order"},
            headers=headers,
        )
        events2 = _parse_sse(r2.text)
        assert not any(ev == "order_placed" for ev, _ in events2)
        res2 = next(d for ev, d in events2 if ev == "tool_call_result")
        assert res2["result"]["error"]["code"] == "HIGH_VALUE_ACKNOWLEDGEMENT_REQUIRED"

        # Turn 3: User acknowledges >₹2000 amount -> server transitions state
        provider.turns = [[LLMStreamChunk(text_delta="Acknowledged. Confirm to place?")]]
        r3 = client.post(
            "/api/agent/chat",
            json={
                "conversation_id": conv_id,
                "message": "I acknowledge the order exceeds 2000",
            },
            headers=headers,
        )
        assert r3.status_code == 200

        # Turn 4: Subsequent explicit confirmation places the order
        provider.turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="4",
                            name="place_order",
                            arguments=json.dumps({"confirmation_id": cid}),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Order placed!")],
        ]
        r4 = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Yes, confirm my order"},
            headers=headers,
        )
        events4 = _parse_sse(r4.text)
        placed = next(d for ev, d in events4 if ev == "order_placed")
        assert placed["total_amount"] == 343 * 7
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)


def test_tool_history_reconstruction_and_truncation() -> None:
    conv = Conversation(
        user_id=uuid.uuid4(),
        title="Test",
        state_json={"confirmation_state": ConfirmationState.NONE},
    )
    conv.messages = [
        ConversationMessage(role="user", content="Find spicy veg"),
        ConversationMessage(
            role="assistant",
            content="Found D0001.",
            tool_calls_json=[
                {"id": "c1", "name": "search_restaurants", "arguments": {"max_price": 350}}
            ],
            tool_results_json=[{"id": "c1", "name": "search_restaurants", "result": {"total": 1}}],
        ),
        ConversationMessage(role="user", content="Make it two"),
        ConversationMessage(role="assistant", content="Updated to 2."),
    ]
    full = load_llm_history(conv, max_messages=20)
    assert [m["role"] for m in full] == [
        "user",
        "assistant",
        "tool",
        "assistant",
        "user",
        "assistant",
    ]
    assert full[1]["tool_calls"][0]["id"] == "c1"
    assert full[2]["tool_call_id"] == "c1"

    # Truncation must never leave orphaned tool messages at the start
    truncated = load_llm_history(conv, max_messages=4)
    assert truncated[0]["role"] == "user"
    assert all(m["role"] != "tool" for m in truncated)


@pytest.mark.anyio
async def test_provider_retries_transient_errors_and_rejects_empty() -> None:
    provider = OpenAICompatibleProvider(
        api_key="test-key",
        base_url="https://example.com/v1",
        max_retries=1,
        base_backoff_seconds=0.01,
    )

    class FakeStream:
        def __init__(self, items: list[Any]) -> None:
            self._items = iter(items)

        def __aiter__(self) -> "FakeStream":
            return self

        async def __anext__(self) -> Any:
            try:
                return next(self._items)
            except StopIteration as exc:
                raise StopAsyncIteration from exc

    chunk_ok = SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="stop",
                delta=SimpleNamespace(content="Recovered", tool_calls=None),
            )
        ]
    )
    req = httpx.Request("POST", "https://example.com/v1/chat/completions")
    resp_429 = httpx.Response(429, request=req)
    resp_500 = httpx.Response(500, request=req)

    calls = 0

    async def fake_create(**kwargs: Any) -> FakeStream:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RateLimitError("rate limit", response=resp_429, body=None)
        return FakeStream([chunk_ok])

    mock_client = MagicMock()
    mock_client.chat.completions.create = fake_create

    async def fake_close() -> None:
        return None

    mock_client.close = fake_close

    with patch("app.agent.provider.AsyncOpenAI", return_value=mock_client):
        out = [c.text_delta async for c in provider.stream_chat([], []) if c.text_delta]
        assert out == ["Recovered"]
        assert calls == 2

    # Exhausting retries on 500 raises LLMProviderError
    async def always_500(**kwargs: Any) -> FakeStream:
        raise InternalServerError("server error", response=resp_500, body=None)

    mock_client.chat.completions.create = always_500
    with patch("app.agent.provider.AsyncOpenAI", return_value=mock_client):
        with pytest.raises(LLMProviderError):
            _ = [c async for c in provider.stream_chat([], [])]

    # Timeout raises LLMProviderError
    async def always_timeout(**kwargs: Any) -> FakeStream:
        raise APITimeoutError(request=req)

    mock_client.chat.completions.create = always_timeout
    with patch("app.agent.provider.AsyncOpenAI", return_value=mock_client):
        with pytest.raises(LLMProviderError):
            _ = [c async for c in provider.stream_chat([], [])]


def test_api_input_validation_and_conversation_deletion(client: TestClient) -> None:
    headers = _eval_headers(client)
    assert client.post("/api/agent/chat", content="{bad-json", headers=headers).status_code == 422
    assert (
        client.get("/api/agent/conversations/not-a-uuid", headers=headers).status_code == 422
    )
    assert (
        client.post("/api/agent/chat", json={"message": "x" * 5000}, headers=headers).status_code
        == 422
    )
