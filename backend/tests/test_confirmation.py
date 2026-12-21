import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session, selectinload

from app.commerce.errors import CommerceError
from app.models.order import Order, OrderConfirmation
from app.models.user import User
from app.services.auth_service import authenticate_bearer_token
from app.services.confirmation_service import confirm_and_place_order


def _eval_headers(
    client: TestClient,
    *,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    budget: int | None = 10000,
) -> dict[str, str]:
    resp = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": "Bengaluru",
            "budget": budget,
        },
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_direct_order_bypass_removed(client: TestClient) -> None:
    headers = _eval_headers(client)
    resp = client.post("/api/orders", headers=headers)
    assert resp.status_code in (404, 405)


def test_preview_does_not_place_order_and_single_use_enforced(
    client: TestClient, db_session: Session
) -> None:
    headers = _eval_headers(client)
    assert (
        client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
        .status_code
        == 200
    )

    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    cid = preview.json()["confirmation_id"]
    assert client.get("/api/orders", headers=headers).json() == []

    # First confirm succeeds
    placed = client.post("/api/orders/confirm", json={"confirmation_id": cid}, headers=headers)
    assert placed.status_code == 201

    # Reusing the same confirmation ID fails
    reused = client.post("/api/orders/confirm", json={"confirmation_id": cid}, headers=headers)
    assert reused.status_code == 409
    assert reused.json()["detail"]["code"] == "CONFIRMATION_ALREADY_USED"

    # Missing confirmation fails
    missing = client.post(
        "/api/orders/confirm", json={"confirmation_id": str(uuid.uuid4())}, headers=headers
    )
    assert missing.status_code == 404


def test_expired_and_foreign_confirmation_rejected(
    client: TestClient, db_session: Session
) -> None:
    headers_a = _eval_headers(client)
    headers_b = _eval_headers(client)

    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers_a)
    cid = client.post("/api/orders/preview", headers=headers_a).json()["confirmation_id"]

    # Foreign user cannot use User A's confirmation
    foreign = client.post(
        "/api/orders/confirm", json={"confirmation_id": cid}, headers=headers_b
    )
    assert foreign.status_code == 404

    # Expired confirmation rejected
    conf = db_session.get(OrderConfirmation, uuid.UUID(cid))
    assert conf is not None
    conf.expires_at = datetime.now(UTC) - timedelta(seconds=10)
    db_session.flush()

    expired = client.post(
        "/api/orders/confirm", json={"confirmation_id": cid}, headers=headers_a
    )
    assert expired.status_code == 409
    assert expired.json()["detail"]["code"] == "CONFIRMATION_EXPIRED"


def test_cart_and_profile_mutations_invalidate_confirmation(client: TestClient) -> None:
    headers = _eval_headers(client)
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
    cid1 = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]

    # Cart mutation invalidates cid1
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
    resp1 = client.post("/api/orders/confirm", json={"confirmation_id": cid1}, headers=headers)
    assert resp1.status_code == 409
    assert resp1.json()["detail"]["code"] == "CONFIRMATION_INVALIDATED"

    # New preview, then profile mutation invalidates cid2
    cid2 = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]
    assert (
        client.patch("/api/me/profile", json={"default_budget": 9000}, headers=headers).status_code
        == 200
    )
    resp2 = client.post("/api/orders/confirm", json={"confirmation_id": cid2}, headers=headers)
    assert resp2.status_code == 409
    assert resp2.json()["detail"]["code"] == "CONFIRMATION_INVALIDATED"


def test_high_value_order_requires_explicit_acknowledgement(client: TestClient) -> None:
    headers = _eval_headers(client, budget=10000)
    # D0001 is ₹343 -> 7 * 343 = ₹2401 > ₹2000
    add = client.post(
        "/api/cart/items", json={"dish_id": "D0001", "quantity": 7}, headers=headers
    )
    assert add.status_code == 200
    assert add.json()["requires_high_value_confirmation"] is True

    preview = client.post("/api/orders/preview", headers=headers)
    assert preview.status_code == 200
    assert preview.json()["requires_high_value_confirmation"] is True
    cid = preview.json()["confirmation_id"]

    # Rejected without high_value_acknowledged=true (and confirmation stays unconsumed!)
    no_ack = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": cid, "high_value_acknowledged": False},
        headers=headers,
    )
    assert no_ack.status_code == 422
    assert no_ack.json()["detail"]["code"] == "HIGH_VALUE_ACKNOWLEDGEMENT_REQUIRED"

    # Succeeds once explicitly acknowledged
    with_ack = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": cid, "high_value_acknowledged": True},
        headers=headers,
    )
    assert with_ack.status_code == 201
    assert with_ack.json()["total_amount"] == 343 * 7


def test_concurrent_confirmation_consumption_allows_only_one_order(
    test_engine: Engine,
) -> None:
    """Use committed rows on test_engine so two threads race on SELECT ... FOR UPDATE."""
    with Session(test_engine) as s:
        from app.schemas.auth import EvalTokenRequest
        from app.services.auth_service import create_eval_user_and_token
        from app.services.cart_service import add_cart_item
        from app.services.confirmation_service import create_order_preview

        token = create_eval_user_and_token(
            s, EvalTokenRequest(diet="nonveg", allergens=[], city="Bengaluru", budget=5000)
        )
        user = authenticate_bearer_token(s, token)
        add_cart_item(s, user, dish_id="D0001", quantity=1)
        preview = create_order_preview(s, user)
        user_id = user.id
        conf_id = preview.confirmation_id

    def _attempt() -> str:
        with Session(test_engine) as thread_db:
            thread_user = thread_db.scalar(
                select(User).options(selectinload(User.profile)).where(User.id == user_id)
            )
            assert thread_user is not None
            try:
                order = confirm_and_place_order(thread_db, thread_user, confirmation_id=conf_id)
                return f"ok:{order.id}"
            except CommerceError as exc:
                thread_db.rollback()
                return f"err:{exc.code}"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _attempt(), range(2)))

    ok_count = sum(1 for r in results if r.startswith("ok:"))
    err_count = sum(1 for r in results if r == "err:CONFIRMATION_ALREADY_USED")
    assert ok_count == 1
    assert err_count == 1

    with Session(test_engine) as verify_db:
        order_count = verify_db.scalar(
            select(func.count()).select_from(Order).where(Order.user_id == user_id)
        )
        assert order_count == 1
