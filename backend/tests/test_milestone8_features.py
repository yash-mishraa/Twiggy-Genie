import asyncio
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.evals.intents import run_intents_eval
from app.models.catalog import Dish
from app.services.context_service import (
    OpenMeteoWeatherProvider,
    WeatherContext,
    build_time_weather_context,
    classify_weather,
    get_meal_period,
    set_weather_provider,
)


def _eval_headers(client: TestClient, *, diet: str = "nonveg") -> dict[str, str]:
    tok = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": [], "city": "Bengaluru", "budget": 5000},
    ).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def test_time_and_weather_context_and_fallback(monkeypatch: object) -> None:
    ist = ZoneInfo("Asia/Kolkata")
    morning_utc = datetime(2026, 12, 21, 8, 30, tzinfo=ist).astimezone(UTC)
    evening_utc = datetime(2026, 12, 21, 17, 30, tzinfo=ist).astimezone(UTC)

    _, m_period = get_meal_period("Bengaluru", now_utc=morning_utc)
    _, e_period = get_meal_period("Mumbai", now_utc=evening_utc)
    assert "morning" in m_period
    assert "evening" in e_period

    assert classify_weather(63, 24.0).condition == "rainy"
    assert classify_weather(0, 36.0).condition == "hot"

    class MockWeather:
        def get_weather(self, latitude: float, longitude: float) -> WeatherContext | None:
            return classify_weather(61, 22.0)

    set_weather_provider(MockWeather())
    try:
        ctx = build_time_weather_context("Bengaluru", 12.97, 77.59, now_utc=morning_utc)
        assert "rainy" in ctx
        assert "22°C" in ctx
    finally:
        set_weather_provider(OpenMeteoWeatherProvider())

    # Disabled weather provider returns None gracefully
    assert settings.weather_provider_enabled is False
    ctx_disabled = build_time_weather_context("Bengaluru", 12.97, 77.59, now_utc=morning_utc)
    assert "Local weather" not in ctx_disabled


def test_three_user_group_order_lifecycle_isolation_and_price_check(
    client: TestClient, db_session: Session
) -> None:
    host_h = _eval_headers(client)
    g1_h = _eval_headers(client)
    g2_h = _eval_headers(client)
    outsider_h = _eval_headers(client)

    # Host creates group
    created = client.post(
        "/api/groups",
        json={"title": "Friday Feast", "display_name": "HostA"},
        headers=host_h,
    )
    assert created.status_code == 201
    group_id = created.json()["id"]
    join_code = created.json()["join_code"]
    assert len(join_code) >= 8

    # Guest 1 & Guest 2 join
    assert (
        client.post(
            "/api/groups/join",
            json={"join_code": join_code, "display_name": "Guest1"},
            headers=g1_h,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/groups/join",
            json={"join_code": join_code, "display_name": "Guest2"},
            headers=g2_h,
        ).status_code
        == 200
    )

    # Outsider cannot view group
    assert client.get(f"/api/groups/{group_id}", headers=outsider_h).status_code == 403

    # Host & Guest1 & Guest2 add items from same restaurant (R001: D0001, D0007)
    r_add1 = client.post(
        f"/api/groups/{group_id}/items",
        json={"dish_id": "D0001", "quantity": 1, "special_instructions": "Extra chutney"},
        headers=g1_h,
    )
    assert r_add1.status_code == 200
    item_g1_id = r_add1.json()["items"][0]["id"]

    r_add2 = client.post(
        f"/api/groups/{group_id}/items",
        json={"dish_id": "D0007", "quantity": 2},
        headers=g2_h,
    )
    assert r_add2.status_code == 200
    assert len(r_add2.json()["participants"]) == 3

    # Guest2 cannot remove Guest1's item
    assert (
        client.delete(f"/api/groups/{group_id}/items/{item_g1_id}", headers=g2_h).status_code == 403
    )

    # Guest2 leaves group -> Guest2's item is removed cleanly
    assert client.post(f"/api/groups/{group_id}/leave", headers=g2_h).status_code == 204
    after_leave = client.get(f"/api/groups/{group_id}", headers=host_h).json()
    assert len(after_leave["participants"]) == 2
    assert len(after_leave["items"]) == 1

    # Host locks group -> modifications blocked
    assert client.post(f"/api/groups/{group_id}/lock", headers=host_h).status_code == 200
    assert (
        client.post(
            f"/api/groups/{group_id}/items",
            json={"dish_id": "D0007", "quantity": 1},
            headers=g1_h,
        ).status_code
        == 409
    )

    # Price change detection before checkout
    dish = db_session.get(Dish, "D0001")
    assert dish is not None
    orig_price = dish.price
    dish.price = orig_price + 25
    db_session.commit()
    try:
        assert (
            client.post(f"/api/groups/{group_id}/preview", headers=host_h).status_code == 409
        )
    finally:
        dish.price = orig_price
        db_session.commit()

    # Host previews & confirms single host-funded order; duplicate checkout is rejected
    prev = client.post(f"/api/groups/{group_id}/preview", headers=host_h)
    assert prev.status_code == 200
    cid = prev.json()["confirmation_id"]
    conf = client.post(
        f"/api/groups/{group_id}/confirm",
        json={"confirmation_id": cid, "high_value_acknowledged": False},
        headers=host_h,
    )
    assert conf.status_code == 201
    assert conf.json()["status"] == "PLACED"
    assert (
        client.post(
            f"/api/groups/{group_id}/confirm",
            json={"confirmation_id": cid, "high_value_acknowledged": False},
            headers=host_h,
        ).status_code
        == 409
    )


def test_hinglish_deterministic_eval_passes() -> None:
    res = asyncio.run(run_intents_eval(dataset="hinglish", live=False))
    assert res["total"] == 12
    assert res["passed"] == 12
    assert res["constraint_violations"] == 0
    assert res["tool_selection_accuracy"] == 1.0
