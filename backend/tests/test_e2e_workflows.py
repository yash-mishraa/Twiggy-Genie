import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agent.schemas import LLMStreamChunk, LLMToolCall
from app.api.routes_agent import get_llm_provider
from app.main import app
from app.models.catalog import Dish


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


def test_logout_revokes_token_immediately(client: TestClient) -> None:
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}

    assert client.get("/api/me/profile", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/me/profile", headers=headers).status_code == 401


def test_agent_set_quantity_and_remove_item_and_full_lifecycle(
    client: TestClient, db_session: Session
) -> None:
    tok = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 5000},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}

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
        # 1. Search spicy under 350 -> add 2 -> set to 3 -> remove -> re-add -> preview -> place
        provider.turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="s1",
                            name="search_restaurants",
                            arguments=json.dumps({"city": "Bengaluru", "max_price": 350}),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Here are dishes under ₹350.")],
        ]
        r1 = client.post(
            "/api/agent/chat",
            json={"message": "I want something spicy under 350"},
            headers=headers,
        )
        ev1 = _parse_sse(r1.text)
        conv_id = next(d["conversation_id"] for ev, d in ev1 if ev == "message_start")
        dish_id = next(d for ev, d in ev1 if ev == "tool_call_result")["result"]["items"][0][
            "dish_id"
        ]

        # 2. Add 2, then set exact quantity to 3 ("Make that three instead")
        provider.turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="a1",
                            name="add_to_cart",
                            arguments=json.dumps({"dish_id": dish_id, "quantity": 2}),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Added 2.")],
        ]
        client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": f"Add 2 of {dish_id}"},
            headers=headers,
        )

        provider.turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="a2",
                            name="add_to_cart",
                            arguments=json.dumps(
                                {"dish_id": dish_id, "quantity": 3, "mode": "set"}
                            ),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Updated quantity to 3.")],
        ]
        r_set = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Make that three instead"},
            headers=headers,
        )
        cart_set = next(d for ev, d in _parse_sse(r_set.text) if ev == "cart_updated")
        assert cart_set["items"][0]["quantity"] == 3

        # 3. Remove item via mode="remove", then add 1 and preview
        provider.turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="a3",
                            name="add_to_cart",
                            arguments=json.dumps({"dish_id": dish_id, "mode": "remove"}),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Removed item from cart.")],
        ]
        r_rem = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Remove the last item"},
            headers=headers,
        )
        cart_rem = next(d for ev, d in _parse_sse(r_rem.text) if ev == "cart_updated")
        assert cart_rem["items"] == []

        # 4. Re-add 1, preview, confirm, verify ETA parity & snapshot immutability
        provider.turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="a4",
                            name="add_to_cart",
                            arguments=json.dumps({"dish_id": dish_id, "quantity": 1}),
                        ),
                        LLMToolCall(id="p1", name="preview_order", arguments="{}"),
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Preview ready. Confirm to place?")],
        ]
        r_prev = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Add 1 and preview"},
            headers=headers,
        )
        preview = next(d for ev, d in _parse_sse(r_prev.text) if ev == "order_preview")
        cid = preview["confirmation_id"]

        provider.turns = [
            [
                LLMStreamChunk(
                    tool_calls=[
                        LLMToolCall(
                            id="pl1",
                            name="place_order",
                            arguments=json.dumps({"confirmation_id": cid}),
                        )
                    ]
                )
            ],
            [LLMStreamChunk(text_delta="Order placed!")],
        ]
        r_place = client.post(
            "/api/agent/chat",
            json={"conversation_id": conv_id, "message": "Yes, place it"},
            headers=headers,
        )
        placed = next(d for ev, d in _parse_sse(r_place.text) if ev == "order_placed")
        assert placed["eta_minutes"] == preview["eta_minutes"]
        assert placed["total_amount"] == preview["total_amount"]

        # Mutate dish price in DB; placed order snapshot must remain unchanged
        dish_obj = db_session.get(Dish, dish_id)
        assert dish_obj is not None
        orig_price = dish_obj.price
        dish_obj.price = orig_price + 500
        db_session.flush()

        fetched_order = client.get(f"/api/orders/{placed['order_id']}", headers=headers)
        assert fetched_order.status_code == 200
        assert fetched_order.json()["total_amount"] == orig_price
    finally:
        app.dependency_overrides.pop(get_llm_provider, None)


def test_cart_set_zero_resets_restaurant_and_failed_update_preserves_cart(
    client: TestClient, db_session: Session
) -> None:
    from app.services.auth_service import authenticate_bearer_token
    from app.services.cart_service import set_cart_dish_quantity

    tok = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 800},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}

    # Add D0001 (₹343)
    res_add = client.post(
        "/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers
    )
    assert res_add.status_code == 200
    assert res_add.json()["restaurant_id"] == "R001"

    # Attempt PATCH exceeding ₹800 budget -> rejected, cart stays qty=1
    item_id = res_add.json()["items"][0]["id"]
    over_budget = client.patch(
        f"/api/cart/items/{item_id}", json={"quantity": 10}, headers=headers
    )
    assert over_budget.status_code == 422
    assert client.get("/api/cart", headers=headers).json()["items"][0]["quantity"] == 1

    # Setting quantity=0 via set_cart_dish_quantity removes item & resets restaurant_id
    user = authenticate_bearer_token(db_session, tok)
    cleared = set_cart_dish_quantity(db_session, user, dish_id="D0001", quantity=0)
    assert cleared.restaurant_id is None
    assert cleared.items == []
