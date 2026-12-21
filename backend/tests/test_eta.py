import math

from fastapi.testclient import TestClient

from app.commerce.eta import calculate_eta_minutes, haversine_km
from app.core.constants import PICKUP_HANDOFF_BUFFER_MINUTES


def test_zero_distance_eta() -> None:
    dist = haversine_km(12.9716, 77.5946, 12.9716, 77.5946)
    assert dist == 0.0
    eta = calculate_eta_minutes(15, 12.9716, 77.5946, 12.9716, 77.5946)
    assert eta == 15 + PICKUP_HANDOFF_BUFFER_MINUTES


def test_known_distance_eta() -> None:
    # ~111.19 km per 1 degree latitude at equator -> at 25 km/h ~ 267 min + 5 min buffer
    dist = haversine_km(0.0, 0.0, 1.0, 0.0)
    assert math.isclose(dist, 111.195, rel_tol=1e-3)
    eta = calculate_eta_minutes(10, 0.0, 0.0, 1.0, 0.0)
    assert eta == 10 + math.ceil((dist / 25.0) * 60.0) + PICKUP_HANDOFF_BUFFER_MINUTES


def test_cart_eta_updates_with_destination_coordinates(client: TestClient) -> None:
    tok = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 5000},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}

    cart1 = client.post(
        "/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers
    )
    assert cart1.status_code == 200
    eta_default = cart1.json()["eta_minutes"]
    assert eta_default is not None and eta_default >= 10

    # Set a far-away default address in Bengaluru
    addr = client.post(
        "/api/me/addresses",
        json={
            "label": "Airport",
            "address_line": "KIA Road, Bengaluru",
            "city": "Bengaluru",
            "latitude": 13.1986,
            "longitude": 77.7066,
            "is_default": True,
        },
        headers=headers,
    )
    assert addr.status_code == 201

    cart2 = client.get("/api/cart", headers=headers)
    assert cart2.status_code == 200
    assert cart2.json()["eta_minutes"] != eta_default
