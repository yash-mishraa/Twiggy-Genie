import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APITimeoutError, OpenAIError
from sqlalchemy.orm import Session

from app.agent.provider import LLMProviderError, OpenAICompatibleProvider
from app.agent.tools import execute_agent_tool
from app.api.routes_orders import stream_user_orders
from app.commerce.errors import CommerceError
from app.models.user import User
from app.services.auth_service import authenticate_bearer_token
from app.services.cart_service import clear_cart, set_cart_dish_quantity
from app.services.order_events import order_event_bus


def _eval_user(
    client: TestClient,
    db_session: Session,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int | None = 500,
) -> tuple[User, dict[str, str]]:
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert resp.status_code == 200
    token = resp.json()["token"]
    user = authenticate_bearer_token(db_session, token)
    assert user is not None
    return user, {"Authorization": f"Bearer {token}"}


def test_cart_budget_rollback_set_remove_and_clear(
    client: TestClient, db_session: Session
) -> None:
    user, headers = _eval_user(client, db_session, diet="nonveg", budget=400)

    # Find two dishes from the same restaurant where 1 fits <=400 and 2+ exceeds 400
    menu = client.get("/api/restaurants/R001/menu", headers=headers).json()
    dish = next(d for d in menu["items"] if 150 <= d["price"] <= 350)
    dish_id = dish["id"]

    # Add 1 item (fits budget)
    r1 = client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=headers)
    assert r1.status_code == 200
    assert r1.json()["restaurant_id"] == "R001"
    assert len(r1.json()["items"]) == 1

    # Attempt to set quantity to 5 (exceeds ₹400 budget) -> must fail and preserve cart
    with pytest.raises(CommerceError):
        set_cart_dish_quantity(db_session, user, dish_id=dish_id, quantity=5)
    after_fail = client.get("/api/cart", headers=headers).json()
    assert len(after_fail["items"]) == 1
    assert after_fail["items"][0]["quantity"] == 1

    # Negative quantity or removing non-existent dish raises HTTP 422 / 404
    with pytest.raises(Exception) as exc_neg:
        set_cart_dish_quantity(db_session, user, dish_id=dish_id, quantity=-1)
    assert getattr(exc_neg.value, "status_code", None) == 422

    with pytest.raises(Exception) as exc_missing:
        set_cart_dish_quantity(db_session, user, dish_id="D9999", quantity=0)
    assert getattr(exc_missing.value, "status_code", None) == 404

    # Setting quantity to 0 removes the last item and resets restaurant_id
    cleared_via_zero = set_cart_dish_quantity(db_session, user, dish_id=dish_id, quantity=0)
    assert cleared_via_zero.items == []
    assert cleared_via_zero.restaurant_id is None

    # Re-add and test clear_cart
    set_cart_dish_quantity(db_session, user, dish_id=dish_id, quantity=1)
    cleared = clear_cart(db_session, user)
    assert cleared.items == []
    assert cleared.restaurant_id is None


def test_agent_group_and_order_tools_end_to_end(
    client: TestClient, db_session: Session
) -> None:
    host, host_headers = _eval_user(client, db_session, diet="nonveg", budget=5000)
    guest, _ = _eval_user(client, db_session, diet="nonveg", budget=5000)

    # Create group via agent tool
    created = execute_agent_tool(
        "create_group_order",
        {"title": "Friday Team Lunch", "display_name": "Host"},
        db=db_session,
        user=host,
        latest_user_message="",
    )
    assert "id" in created and "join_code" in created
    group_id = created["id"]

    # Guest joins and adds an item, then removes it and leaves
    joined = execute_agent_tool(
        "join_group_order",
        {"join_code": created["join_code"], "display_name": "Guest"},
        db=db_session,
        user=guest,
        latest_user_message="",
    )
    assert joined["id"] == group_id

    added = execute_agent_tool(
        "add_to_group_order",
        {"group_id": group_id, "dish_id": "D0001", "quantity": 1, "special_instructions": "hot"},
        db=db_session,
        user=guest,
        latest_user_message="",
    )
    assert len(added["items"]) == 1
    item_id = added["items"][0]["id"]

    viewed = execute_agent_tool(
        "view_group_order",
        {"group_id": group_id},
        db=db_session,
        user=host,
        latest_user_message="",
    )
    assert len(viewed["items"]) == 1

    removed = execute_agent_tool(
        "remove_from_group_order",
        {"group_id": group_id, "item_id": item_id},
        db=db_session,
        user=guest,
        latest_user_message="",
    )
    assert removed["items"] == []

    left = execute_agent_tool(
        "leave_group_order",
        {"group_id": group_id},
        db=db_session,
        user=guest,
        latest_user_message="",
    )
    assert left == {"group_id": group_id, "left": True}

    # Host adds item and locks group
    execute_agent_tool(
        "add_to_group_order",
        {"group_id": group_id, "dish_id": "D0001", "quantity": 1},
        db=db_session,
        user=host,
        latest_user_message="",
    )
    locked = execute_agent_tool(
        "lock_group_order",
        {"group_id": group_id},
        db=db_session,
        user=host,
        latest_user_message="",
    )
    assert locked["status"] == "LOCKED"

    # Also verify track_order, cancel_order, unknown tool, and invalid UUID
    unknown = execute_agent_tool(
        "nonexistent_tool", {}, db=db_session, user=host, latest_user_message=""
    )
    assert unknown["error"]["code"] == "UNKNOWN_TOOL"
    invalid = execute_agent_tool(
        "track_order",
        {"order_id": "not-a-uuid"},
        db=db_session,
        user=host,
        latest_user_message="",
    )
    assert invalid["error"]["code"] == "INVALID_INPUT"

    cart_res = client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 1},
        headers=host_headers,
    )
    assert cart_res.status_code == 200
    prev = client.post("/api/orders/preview", headers=host_headers).json()
    placed = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": prev["confirmation_id"]},
        headers=host_headers,
    ).json()
    tracked = execute_agent_tool(
        "track_order",
        {"order_id": placed["id"]},
        db=db_session,
        user=host,
        latest_user_message="",
    )
    assert tracked["status"] == "PLACED"
    cancelled = execute_agent_tool(
        "cancel_order",
        {"order_id": placed["id"]},
        db=db_session,
        user=host,
        latest_user_message="",
    )
    assert cancelled["status"] == "CANCELLED"


def test_order_sse_stream_snapshot_and_user_isolation(
    client: TestClient, db_session: Session
) -> None:
    user_a, _ = _eval_user(client, db_session)
    user_b, _ = _eval_user(client, db_session)

    class FakeRequest:
        def __init__(self) -> None:
            self.checks = 0

        async def is_disconnected(self) -> bool:
            self.checks += 1
            return self.checks > 1

    async def _run_stream() -> tuple[list[str], str]:
        req = FakeRequest()
        resp = await stream_user_orders(req, user=user_a, db=db_session)  # type: ignore[arg-type]
        chunks: list[str] = []
        gen = resp.body_iterator
        first = await anext(gen)  # type: ignore[call-overload]
        chunks.append(first if isinstance(first, str) else first.decode())

        # Publish event for user_b (must be ignored by user_a's queue) and user_a
        now = datetime.now(UTC)
        order_event_bus.publish_order_status(
            SimpleNamespace(  # type: ignore[arg-type]
                id=uuid.uuid4(),
                user_id=user_b.id,
                restaurant_id="R001",
                restaurant_name="Other",
                status="DELIVERED",
                total_amount=100,
                eta_minutes=20,
                status_updated_at=now,
            )
        )
        ord_a_id = uuid.uuid4()
        order_event_bus.publish_order_status(
            SimpleNamespace(  # type: ignore[arg-type]
                id=ord_a_id,
                user_id=user_a.id,
                restaurant_id="R001",
                restaurant_name="Mine",
                status="ACCEPTED",
                total_amount=200,
                eta_minutes=25,
                status_updated_at=now,
            )
        )

        second = await anext(gen)  # type: ignore[call-overload]
        chunks.append(second if isinstance(second, str) else second.decode())

        with pytest.raises(StopAsyncIteration):
            await anext(gen)  # type: ignore[call-overload]
        return chunks, str(ord_a_id)

    events, ord_a_id = asyncio.run(_run_stream())
    assert "event: orders_snapshot" in events[0]
    assert "event: order_status" in events[1]
    assert ord_a_id in events[1]
    assert "DELIVERED" not in events[1]


def test_openai_provider_streaming_retry_and_fallback() -> None:
    provider = OpenAICompatibleProvider(
        api_key="sk-secret-do-not-leak",
        base_url="https://example.invalid/v1",
        model="test-model",
        timeout_seconds=5.0,
        max_retries=1,
        base_backoff_seconds=0.0,
    )

    async def _fake_stream_success() -> AsyncIterator[Any]:
        yield SimpleNamespace(choices=[])
        yield SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason=None,
                    delta=SimpleNamespace(content="Hello ", tool_calls=None),
                )
            ]
        )
        yield SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="tool_calls",
                    delta=SimpleNamespace(
                        content=None,
                        tool_calls=[
                            SimpleNamespace(
                                index=0,
                                id="call_1",
                                function=SimpleNamespace(name="search_", arguments='{"city":'),
                            ),
                            SimpleNamespace(
                                index=0,
                                id=None,
                                function=SimpleNamespace(name="restaurants", arguments='"Delhi"}'),
                            ),
                        ],
                    ),
                )
            ]
        )

    fake_req = httpx.Request("POST", "https://example.invalid/v1/chat/completions")
    create_mock = AsyncMock(
        side_effect=[APITimeoutError(request=fake_req), _fake_stream_success()]
    )
    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create_mock)),
        close=AsyncMock(),
    )

    async def _collect() -> list[Any]:
        out: list[Any] = []
        with patch("app.agent.provider.AsyncOpenAI", return_value=fake_client):
            async for chunk in provider.stream_chat(
                [{"role": "user", "content": "hi"}],
                tools=[{"type": "function", "function": {"name": "search_restaurants"}}],
            ):
                out.append(chunk)
        return out

    chunks = asyncio.run(_collect())
    assert chunks[0].text_delta == "Hello "
    final = chunks[-1]
    assert len(final.tool_calls) == 1
    assert final.tool_calls[0].name == "search_restaurants"
    assert json.loads(final.tool_calls[0].arguments) == {"city": "Delhi"}

    # Non-retryable OpenAIError raises sanitized LLMProviderError without leaking api_key
    err_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=AsyncMock(side_effect=OpenAIError("bad sk-secret")))
        ),
        close=AsyncMock(),
    )

    async def _fail() -> None:
        with patch("app.agent.provider.AsyncOpenAI", return_value=err_client):
            async for _ in provider.stream_chat([{"role": "user", "content": "hi"}], tools=[]):
                pass

    with pytest.raises(LLMProviderError) as exc_err:
        asyncio.run(_fail())
    assert "sk-secret" not in str(exc_err.value)
