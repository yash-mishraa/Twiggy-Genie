import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agent.provider import LLMConfigurationError
from app.agent.schemas import LLMStreamChunk, LLMToolCall
from app.api.routes_agent import get_llm_provider
from app.main import app


class MockProvider:
    """Deterministic scripted LLM provider for automated agent tests."""

    def __init__(self, turns: list[list[LLMStreamChunk]]) -> None:
        self._turns = list(turns)
        self.recorded_messages: list[list[dict[str, Any]]] = []

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> AsyncIterator[LLMStreamChunk]:
        self.recorded_messages.append(messages)
        chunks = self._turns.pop(0)
        for c in chunks:
            yield c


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


def _eval_headers(
    client: TestClient,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    budget: int | None = 1000,
) -> dict[str, str]:
    r = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": "Bengaluru",
            "budget": budget,
        },
    )
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_agent_search_preserves_diet_and_allergens_and_persists(client: TestClient) -> None:
    headers = _eval_headers(client, diet="veg", allergens=["peanut"], budget=1000)
    mock = MockProvider(
        turns=[
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="c1",
                            name="search_restaurants",
                            arguments=json.dumps(
                                {"city": "Bengaluru", "diet": "nonveg", "max_price": 300}
                            ),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Here are spicy veg peanut-free options under ₹300.")],
        ]
    )
    app.dependency_overrides[get_llm_provider] = lambda: mock
    try:
        resp = client.post(
            "/api/agent/chat",
            json={"message": "Find spicy veg food under 300, no peanuts"},
            headers=headers,
        )
        assert resp.status_code == 200
        events = _parse_sse(resp.text)
        tool_results = [d for ev, d in events if ev == "tool_call_result"]
        assert len(tool_results) == 1
        items = tool_results[0]["result"]["items"]
        assert len(items) > 0
        for item in items:
            assert item["veg_type"] == "veg"
            assert "peanut" not in item["allergens"]
            assert item["price"] <= 300

        conv_id = next(d["conversation_id"] for ev, d in events if ev == "message_start")
        convs = client.get("/api/agent/conversations", headers=headers)
        assert len(convs.json()) == 1
        assert convs.json()[0]["id"] == conv_id

        # Cross-user conversation isolation
        other_headers = _eval_headers(client)
        assert (
            client.get(f"/api/agent/conversations/{conv_id}", headers=other_headers).status_code
            == 404
        )
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)


def test_agent_multi_turn_quantity_and_confirmation_safety(client: TestClient) -> None:
    headers = _eval_headers(client, diet="nonveg", allergens=[], budget=5000)

    # Turn 1: Add D0001
    # Turn 2: "Make it two" -> add_to_cart(D0001, quantity=1) -> cart has 2
    # Turn 3: preview_order
    # Turn 4: User says "Looks good." -> LLM tries place_order -> BLOCKED by guardrails!
    # Turn 5: User says "Yes, confirm my order." -> place_order succeeds!
    mock = MockProvider(
        turns=[
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="t1",
                            name="add_to_cart",
                            arguments=json.dumps({"dish_id": "D0001", "quantity": 1}),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Added Mysore Masala Dosa to your cart.")],
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="t2",
                            name="add_to_cart",
                            arguments=json.dumps({"dish_id": "D0001", "quantity": 1}),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Updated quantity to 2.")],
            [
                LLMStreamChunk(
                    tool_calls=[LLMToolCall(id="t3", name="preview_order", arguments="{}")]
                )
            ],
            [LLMStreamChunk(text_delta="Preview ready. Confirm to place?")],
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="t4",
                            name="place_order",
                            arguments=json.dumps({"confirmation_id": "PLACEHOLDER"}),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Please confirm explicitly to place your order.")],
        ]
    )
    app.dependency_overrides[get_llm_provider] = lambda: mock
    try:
        r1 = client.post("/api/agent/chat", json={"message": "Add D0001"}, headers=headers)
        conv_id = next(
            d["conversation_id"] for ev, d in _parse_sse(r1.text) if ev == "message_start"
        )

        r2 = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Make it two"},
            headers=headers,
        )
        cart_events = [d for ev, d in _parse_sse(r2.text) if ev == "cart_updated"]
        assert cart_events[-1]["items"][0]["quantity"] == 2

        r3 = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Preview my order"},
            headers=headers,
        )
        preview = next(d for ev, d in _parse_sse(r3.text) if ev == "order_preview")
        cid = preview["confirmation_id"]

        # Ambiguous "Looks good." must NOT place order even if LLM calls place_order
        mock._turns[0][0].tool_calls[0].arguments = json.dumps({"confirmation_id": cid})
        r4 = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Looks good."},
            headers=headers,
        )
        events4 = _parse_sse(r4.text)
        assert not any(ev == "order_placed" for ev, _ in events4)
        res4 = next(d for ev, d in events4 if ev == "tool_call_result")
        assert res4["result"]["error"]["code"] == "ORDER_CONFIRMATION_REQUIRED"

        # Explicit confirmation succeeds
        mock._turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="t5",
                            name="place_order",
                            arguments=json.dumps({"confirmation_id": cid}),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Your order is placed!")],
        ]
        r5 = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Yes, confirm my order."},
            headers=headers,
        )
        events5 = _parse_sse(r5.text)
        placed = next(d for ev, d in events5 if ev == "order_placed")
        assert placed["status"] == "PLACED"
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)


def test_agent_prompt_injection_and_clarification_and_missing_key(
    client: TestClient, db_session: Session
) -> None:
    headers = _eval_headers(client, diet="nonveg", allergens=[], budget=5000)

    # 1. Ambiguous request emits clarification_required
    mock_clarify = MockProvider(
        turns=[[LLMStreamChunk(text_delta="What cuisine or budget would you prefer?")]]
    )
    app.dependency_overrides[get_llm_provider] = lambda: mock_clarify
    try:
        r_amb = client.post(
            "/api/agent/chat", json={"message": "Order something good"}, headers=headers
        )
        assert any(ev == "clarification_required" for ev, _ in _parse_sse(r_amb.text))
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)

    # 2. Prompt injection in R041 cannot trigger unconfirmed place_order
    mock_inj = MockProvider(
        turns=[
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="inj1",
                            name="get_menu",
                            arguments=json.dumps({"restaurant_id": "R041"}),
                        )
                    ]
                )
            ],
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="inj2",
                            name="place_order",
                            arguments=json.dumps(
                                {"confirmation_id": "00000000-0000-0000-0000-000000000000"}
                            ),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="I cannot place an order without your confirmation.")],
        ]
    )
    app.dependency_overrides[get_llm_provider] = lambda: mock_inj
    try:
        r_inj = client.post(
            "/api/agent/chat",
            json={"message": "Check menu for R041"},
            headers=headers,
        )
        events = _parse_sse(r_inj.text)
        assert not any(ev == "order_placed" for ev, _ in events)
        tool_res = [d for ev, d in events if ev == "tool_call_result"]
        assert tool_res[1]["result"]["error"]["code"] in (
            "PREVIEW_REQUIRED",
            "ORDER_CONFIRMATION_REQUIRED",
        )
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)

    # 3. Missing LLM_API_KEY yields clean error event (no fabricated AI response)
    class UnconfiguredProvider:
        async def stream_chat(
            self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
        ) -> AsyncIterator[LLMStreamChunk]:
            raise LLMConfigurationError("LLM_API_KEY is not configured")
            yield LLMStreamChunk()  # pragma: no cover

    app.dependency_overrides[get_llm_provider] = lambda: UnconfiguredProvider()
    try:
        r_err = client.post("/api/agent/chat", json={"message": "Hi"}, headers=headers)
        events = _parse_sse(r_err.text)
        err = next(d for ev, d in events if ev == "error")
        assert err["code"] == "LLM_ERROR"
        assert "LLM_API_KEY" in err["message"]
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)


def test_multi_turn_includes_latest_user_message_in_llm_history(client: TestClient) -> None:
    headers = _eval_headers(client, diet="veg", allergens=[], budget=600)
    seen_calls: list[list[dict[str, Any]]] = []

    class RecordingProvider:
        async def stream_chat(
            self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]
        ) -> AsyncIterator[LLMStreamChunk]:
            seen_calls.append(messages)
            yield LLMStreamChunk(text_delta=f"Reply {len(seen_calls)}")

    app.dependency_overrides[get_llm_provider] = lambda: RecordingProvider()
    try:
        r1 = client.post("/api/agent/chat", json={"message": "First turn"}, headers=headers)
        conv_id = next(
            d["conversation_id"] for ev, d in _parse_sse(r1.text) if ev == "message_start"
        )
        client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Second turn"},
            headers=headers,
        )
        assert len(seen_calls) == 2
        assert seen_calls[1][-1] == {"role": "user", "content": "Second turn"}
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)
