import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.agent.tools import execute_agent_tool
from app.core.config import settings
from app.models.catalog import Dish
from app.models.group_order import GroupOrder
from app.models.user import User
from app.services.auth_service import authenticate_bearer_token
from app.services.context_service import OpenMeteoWeatherProvider
from app.services.order_service import get_order
from app.services.preference_service import get_or_create_preference_memory


def _eval_headers(
    client: TestClient,
    *,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 5000,
) -> dict[str, str]:
    tok = client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    ).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def _user_from_headers(db: Session, headers: dict[str, str]) -> User:
    raw = headers["Authorization"].removeprefix("Bearer ").strip()
    return authenticate_bearer_token(db, raw)


def test_group_order_duplicate_join_expiry_and_double_checkout_guard(
    client: TestClient, db_session: Session
) -> None:
    host_h = _eval_headers(client)
    guest_h = _eval_headers(client)

    created = client.post(
        "/api/groups",
        json={"title": "M9 Concurrency Feast", "display_name": "Host"},
        headers=host_h,
    )
    assert created.status_code == 201
    gid = created.json()["id"]
    code = created.json()["join_code"]

    # Duplicate join is idempotent
    j1 = client.post(
        "/api/groups/join", json={"join_code": code, "display_name": "G1"}, headers=guest_h
    )
    j2 = client.post(
        "/api/groups/join", json={"join_code": code, "display_name": "G1"}, headers=guest_h
    )
    assert j1.status_code == 200
    assert j2.status_code == 200
    assert len(j2.json()["participants"]) == 2

    # Add item, lock, preview, confirm once -> second confirm must fail 409
    dish = db_session.query(Dish).filter(Dish.price <= 500).first()
    assert dish is not None
    add_res = client.post(
        f"/api/groups/{gid}/items",
        json={"dish_id": dish.id, "quantity": 1},
        headers=guest_h,
    )
    assert add_res.status_code == 200
    assert client.post(f"/api/groups/{gid}/lock", headers=host_h).status_code == 200

    prev = client.post(f"/api/groups/{gid}/preview", headers=host_h)
    assert prev.status_code == 200
    cid = prev.json()["confirmation_id"]

    c1 = client.post(
        f"/api/groups/{gid}/confirm",
        json={"confirmation_id": cid, "high_value_acknowledged": True},
        headers=host_h,
    )
    assert c1.status_code == 201
    c2 = client.post(
        f"/api/groups/{gid}/confirm",
        json={"confirmation_id": cid, "high_value_acknowledged": True},
        headers=host_h,
    )
    assert c2.status_code == 409

    # Expired group invitation returns 409 GROUP_EXPIRED
    exp_grp = client.post(
        "/api/groups",
        json={"title": "Expired Feast", "display_name": "Host"},
        headers=host_h,
    ).json()
    grp_row = db_session.get(GroupOrder, uuid.UUID(exp_grp["id"]))
    assert grp_row is not None
    grp_row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.commit()
    exp_join = client.post(
        "/api/groups/join",
        json={"join_code": exp_grp["join_code"], "display_name": "LateGuest"},
        headers=guest_h,
    )
    assert exp_join.status_code == 409


def test_agent_group_remove_and_leave_tools(client: TestClient, db_session: Session) -> None:
    host_h = _eval_headers(client)
    guest_h = _eval_headers(client)
    host = _user_from_headers(db_session, host_h)
    guest = _user_from_headers(db_session, guest_h)

    created = client.post(
        "/api/groups",
        json={"title": "Agent Group Tools", "display_name": "Host"},
        headers=host_h,
    ).json()
    gid = created["id"]
    client.post(
        "/api/groups/join",
        json={"join_code": created["join_code"], "display_name": "Guest"},
        headers=guest_h,
    )

    dish = db_session.query(Dish).filter(Dish.price <= 500).first()
    assert dish is not None
    added = client.post(
        f"/api/groups/{gid}/items",
        json={"dish_id": dish.id, "quantity": 1},
        headers=guest_h,
    ).json()
    item_id = added["items"][0]["id"]

    # Guest removes own item via agent tool
    removed = execute_agent_tool(
        "remove_from_group_order",
        {"group_id": gid, "item_id": item_id},
        db=db_session,
        user=guest,
        latest_user_message="remove my item",
    )
    assert removed["items"] == []
    assert removed["restaurant_id"] is None

    # Host cannot leave via agent tool
    host_leave = execute_agent_tool(
        "leave_group_order",
        {"group_id": gid},
        db=db_session,
        user=host,
        latest_user_message="leave group",
    )
    assert host_leave["error"]["code"] == "HOST_CANNOT_LEAVE"

    # Guest can leave via agent tool
    guest_leave = execute_agent_tool(
        "leave_group_order",
        {"group_id": gid},
        db=db_session,
        user=guest,
        latest_user_message="leave group",
    )
    assert guest_leave["left"] is True


def test_weather_provider_cache_timeout_and_invalid_json(monkeypatch: object) -> None:
    provider = OpenMeteoWeatherProvider()
    with patch.object(settings, "weather_provider_enabled", True):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"current": {"temperature_2m": 28.0, "weather_code": 61}}

        with patch("app.services.context_service.httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = mock_resp
            first = provider.get_weather(12.9716, 77.5946)
            second = provider.get_weather(12.9716, 77.5946)
            assert first is not None and first.condition == "rainy"
            assert second == first
            # Cached hit means only 1 HTTP call
            assert mock_client.return_value.__enter__.return_value.get.call_count == 1

        # Timeout degrades gracefully to None
        provider_err = OpenMeteoWeatherProvider()
        with patch("app.services.context_service.httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.side_effect = httpx.ReadTimeout(
                "timeout"
            )
            assert provider_err.get_weather(19.076, 72.8777) is None

        # Malformed JSON degrades gracefully to None
        bad_resp = MagicMock()
        bad_resp.raise_for_status.return_value = None
        bad_resp.json.return_value = {"unexpected": {}}
        with patch("app.services.context_service.httpx.Client") as mock_client:
            mock_client.return_value.__enter__.return_value.get.return_value = bad_resp
            assert provider_err.get_weather(28.6139, 77.209) is None


def test_journey_a_preferences_and_order_update(client: TestClient, db_session: Session) -> None:
    headers = _eval_headers(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1500)
    user = _user_from_headers(db_session, headers)

    # Search veg non-peanut dish
    dish = (
        db_session.query(Dish)
        .filter(Dish.veg_type == "veg", Dish.price <= 500)
        .first()
    )
    assert dish is not None

    # Add to cart, preview, confirm
    add_cart = client.post(
        "/api/cart/items", json={"dish_id": dish.id, "quantity": 1}, headers=headers
    )
    assert add_cart.status_code == 200
    prev = client.post("/api/orders/preview", json={}, headers=headers).json()
    placed = client.post(
        "/api/orders/confirm",
        json={"confirmation_id": prev["confirmation_id"], "high_value_acknowledged": True},
        headers=headers,
    )
    assert placed.status_code == 201
    order = get_order(db_session, user, uuid.UUID(placed.json()["id"]))
    assert order.status == "PLACED"

    # Preference memory records order signals
    prefs = get_or_create_preference_memory(db_session, user)
    assert prefs.cuisine_scores or prefs.dish_scores
