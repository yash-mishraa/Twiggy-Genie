from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.constants import (
    ORDER_STATUS_ACCEPTED,
    ORDER_STATUS_CANCELLED,
    ORDER_STATUS_DELIVERED,
    ORDER_STATUS_OUT_FOR_DELIVERY,
    ORDER_STATUS_PLACED,
    ORDER_STATUS_PREPARING,
)
from app.models.order import Order
from app.services.order_service import simulate_due_orders


def _setup_cart_order(client: TestClient) -> tuple[dict[str, str], str]:
    tok = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 5000},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}
    assert (
        client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 2}, headers=headers)
        .status_code
        == 200
    )
    preview_resp = client.post("/api/orders/preview", headers=headers)
    assert preview_resp.status_code == 200
    confirmation_id = preview_resp.json()["confirmation_id"]

    order_resp = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": confirmation_id},
        headers=headers,
    )
    assert order_resp.status_code == 201
    assert order_resp.json()["status"] == ORDER_STATUS_PLACED
    return headers, str(order_resp.json()["id"])


def test_order_lifecycle_simulator_and_late_cancellation(
    client: TestClient, db_session: Session
) -> None:
    headers, order_id = _setup_cart_order(client)

    # Advance through PLACED -> ACCEPTED -> PREPARING via deterministic simulator
    t1 = datetime.now(UTC) + timedelta(seconds=60)
    assert simulate_due_orders(db_session, now=t1, step_seconds=30) >= 1
    assert client.get(f"/api/orders/{order_id}", headers=headers).json()["status"] == (
        ORDER_STATUS_ACCEPTED
    )

    t2 = t1 + timedelta(seconds=60)
    assert simulate_due_orders(db_session, now=t2, step_seconds=30) >= 1
    assert client.get(f"/api/orders/{order_id}", headers=headers).json()["status"] == (
        ORDER_STATUS_PREPARING
    )

    # Cancellation rejected once PREPARING
    cancel_late = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancel_late.status_code == 409

    # Advance to OUT_FOR_DELIVERY -> DELIVERED
    t3 = t2 + timedelta(seconds=60)
    simulate_due_orders(db_session, now=t3, step_seconds=30)
    assert client.get(f"/api/orders/{order_id}", headers=headers).json()["status"] == (
        ORDER_STATUS_OUT_FOR_DELIVERY
    )

    t4 = t3 + timedelta(seconds=60)
    simulate_due_orders(db_session, now=t4, step_seconds=30)
    order = db_session.get(Order, order_id)
    assert order is not None and order.status == ORDER_STATUS_DELIVERED


def test_valid_cancellation_and_cross_user_order_isolation(client: TestClient) -> None:
    headers_a, order_id = _setup_cart_order(client)
    other_tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Mumbai", "budget": 500},
    ).json()["token"]
    headers_b = {"Authorization": f"Bearer {other_tok}"}

    # Cross-user order access & cancel rejected
    assert client.get(f"/api/orders/{order_id}", headers=headers_b).status_code == 404
    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers_b).status_code == 404

    # Owner can cancel in PLACED state
    cancel_ok = client.post(f"/api/orders/{order_id}/cancel", headers=headers_a)
    assert cancel_ok.status_code == 200
    assert cancel_ok.json()["status"] == ORDER_STATUS_CANCELLED
