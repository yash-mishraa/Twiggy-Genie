import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agent.prompts import build_system_prompt
from app.agent.state import build_state_summary
from app.core.constants import (
    ORDER_STATUS_ACCEPTED,
    ORDER_STATUS_DELIVERED,
    ORDER_STATUS_OUT_FOR_DELIVERY,
    ORDER_STATUS_PLACED,
    ORDER_STATUS_PREPARING,
)
from app.models.conversation import Conversation
from app.services.auth_service import authenticate_bearer_token
from app.services.order_events import order_event_bus
from app.services.order_service import get_order, simulate_due_orders


def _eval_token(
    client: TestClient, *, diet: str = "nonveg", allergens: list[str] | None = None
) -> tuple[str, dict[str, str]]:
    tok = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": "Bengaluru",
            "budget": 5000,
        },
    ).json()["token"]
    return tok, {"Authorization": f"Bearer {tok}"}


def _place_order_for_dish(
    client: TestClient,
    headers: dict[str, str],
    dish_id: str,
    *,
    address_id: str | None = None,
) -> dict[str, Any]:
    assert (
        client.post("/api/cart/items", json={"dish_id": dish_id, "quantity": 1}, headers=headers)
        .status_code
        == 200
    )
    preview_payload = {"address_id": address_id} if address_id else {}
    prev = client.post("/api/orders/preview", json=preview_payload, headers=headers)
    assert prev.status_code == 200
    cid = prev.json()["confirmation_id"]
    placed = client.post("/api/orders/confirm", json={"confirmation_id": cid}, headers=headers)
    assert placed.status_code == 201
    return dict(placed.json())


def test_preference_memory_lifecycle_isolation_and_safety(
    client: TestClient, db_session: Session
) -> None:
    tok_a, headers_a = _eval_token(client, diet="veg", allergens=["peanut"])
    _, headers_b = _eval_token(client, diet="veg", allergens=[])

    # Empty order history starts clean
    empty = client.get("/api/me/preferences", headers=headers_a).json()
    assert empty["order_count"] == 0
    assert empty["cuisine_scores"] == {}

    # Place two orders for User A -> learned preferences update with recency decay
    _place_order_for_dish(client, headers_a, "D0001")
    _place_order_for_dish(client, headers_a, "D0007")

    mem_a = client.get("/api/me/preferences", headers=headers_a).json()
    assert mem_a["order_count"] == 2
    assert len(mem_a["cuisine_scores"]) >= 1
    assert len(mem_a["dish_scores"]) >= 2
    assert mem_a["avg_spend"] > 0

    # User B remains completely isolated
    mem_b = client.get("/api/me/preferences", headers=headers_b).json()
    assert mem_b["order_count"] == 0

    # Explicit likes/dislikes override & prompt guardrails preserve diet/allergens
    patched = client.patch(
        "/api/me/preferences",
        json={"explicit_likes": ["Masala Dosa"], "explicit_dislikes": ["Mushroom"]},
        headers=headers_a,
    ).json()
    assert patched["explicit_likes"] == ["Masala Dosa"]
    assert patched["explicit_dislikes"] == ["Mushroom"]

    user_a = authenticate_bearer_token(db_session, tok_a)
    conv = Conversation(user_id=user_a.id, title="Pref test", state_json={})
    db_session.add(conv)
    db_session.flush()
    prompt = build_system_prompt(user_a, build_state_summary(db_session, user_a, conv))
    assert "Diet: veg" in prompt
    assert "Allergens to exclude: peanut" in prompt
    assert "Masala Dosa" in prompt

    # Cancelled order does not increment order_count
    cancelled_order = _place_order_for_dish(client, headers_a, "D0011")
    count_before_cancel = client.get("/api/me/preferences", headers=headers_a).json()["order_count"]
    assert (
        client.post(f"/api/orders/{cancelled_order['id']}/cancel", headers=headers_a).status_code
        == 200
    )
    assert (
        client.get("/api/me/preferences", headers=headers_a).json()["order_count"]
        == count_before_cancel
    )

    # Clear memory resets learned & explicit preferences
    cleared = client.delete("/api/me/preferences", headers=headers_a).json()
    assert cleared["order_count"] == 0
    assert cleared["explicit_likes"] == []
    assert cleared["cuisine_scores"] == {}


def test_address_crud_isolation_active_order_guard_and_non_default_selection(
    client: TestClient,
) -> None:
    _, headers_a = _eval_token(client)
    _, headers_b = _eval_token(client)

    initial_addrs = client.get("/api/me/addresses", headers=headers_a).json()
    assert len(initial_addrs) == 1
    assert initial_addrs[0]["label"] == "City Center (Fallback)"

    a1 = client.post(
        "/api/me/addresses",
        json={
            "label": "Home",
            "address_line": "12 MG Road",
            "city": "Bengaluru",
            "is_default": True,
        },
        headers=headers_a,
    )
    assert a1.status_code == 201
    addr1_id = a1.json()["id"]

    a2 = client.post(
        "/api/me/addresses",
        json={
            "label": "Office",
            "address_line": "99 Indiranagar",
            "city": "Bengaluru",
            "is_default": False,
        },
        headers=headers_a,
    )
    assert a2.status_code == 201
    addr2_id = a2.json()["id"]

    # Cross-user isolation
    assert (
        client.put(
            f"/api/me/addresses/{addr1_id}",
            json={"label": "Hacked"},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.delete(f"/api/me/addresses/{addr1_id}", headers=headers_b).status_code == 404

    # Edit non-default address and order using it without changing default
    upd = client.put(
        f"/api/me/addresses/{addr2_id}",
        json={"address_line": "100 Indiranagar"},
        headers=headers_a,
    )
    assert upd.status_code == 200
    assert upd.json()["address_line"] == "100 Indiranagar"

    order = _place_order_for_dish(client, headers_a, "D0001", address_id=addr2_id)
    assert order["delivery_address_snapshot"]["address_line"] == "100 Indiranagar"

    # Default address remained Home (addr1)
    all_addrs = client.get("/api/me/addresses", headers=headers_a).json()
    defaults = [a["id"] for a in all_addrs if a["is_default"]]
    assert defaults == [addr1_id]

    # Deleting addr2 fails while active order references it (409)
    assert client.delete(f"/api/me/addresses/{addr2_id}", headers=headers_a).status_code == 409

    # Cancelling the order allows deleting addr2
    assert client.post(f"/api/orders/{order['id']}/cancel", headers=headers_a).status_code == 200
    assert client.delete(f"/api/me/addresses/{addr2_id}", headers=headers_a).status_code == 204

    # Set default works
    assert (
        client.post(f"/api/me/addresses/{addr1_id}/default", headers=headers_a).status_code == 200
    )


def test_live_order_simulator_separation_and_event_bus(
    client: TestClient, db_session: Session
) -> None:
    tok_a, headers_a = _eval_token(client)
    tok_b, _ = _eval_token(client)
    user_a = authenticate_bearer_token(db_session, tok_a)
    user_b = authenticate_bearer_token(db_session, tok_b)

    placed = _place_order_for_dish(client, headers_a, "D0001")
    order_id = str(placed["id"])

    # GET /api/orders/{id} must NOT advance status by itself
    assert client.get(f"/api/orders/{order_id}", headers=headers_a).json()["status"] == (
        ORDER_STATUS_PLACED
    )

    q_a = order_event_bus.subscribe(user_a.id)
    q_b = order_event_bus.subscribe(user_b.id)
    try:
        t = datetime.now(UTC) + timedelta(seconds=45)
        for expected in (
            ORDER_STATUS_ACCEPTED,
            ORDER_STATUS_PREPARING,
            ORDER_STATUS_OUT_FOR_DELIVERY,
            ORDER_STATUS_DELIVERED,
        ):
            assert simulate_due_orders(db_session, now=t, step_seconds=30) >= 1
            ev = q_a.get_nowait()
            assert ev["order_id"] == order_id
            assert ev["status"] == expected
            assert q_b.empty()
            t = t + timedelta(seconds=45)

        # Delivered order never progresses further
        assert simulate_due_orders(db_session, now=t + timedelta(minutes=5), step_seconds=30) == 0
        assert get_order(db_session, user_a, uuid.UUID(order_id)).status == ORDER_STATUS_DELIVERED
    finally:
        order_event_bus.unsubscribe(user_a.id, q_a)
        order_event_bus.unsubscribe(user_b.id, q_b)

    # /api/orders/stream requires authentication
    assert client.get("/api/orders/stream").status_code == 401
    assert asyncio.iscoroutinefunction(order_event_bus.subscribe) is False
