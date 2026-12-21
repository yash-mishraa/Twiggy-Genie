from fastapi.testclient import TestClient


def test_restaurant_and_menu_lookup(client: TestClient) -> None:
    r = client.get("/api/restaurants/R001")
    assert r.status_code == 200
    assert r.json()["id"] == "R001"

    menu = client.get("/api/restaurants/R001/menu")
    assert menu.status_code == 200
    assert menu.json()["total"] == 25

    dish = client.get("/api/dishes/D0001")
    assert dish.status_code == 200
    assert dish.json()["id"] == "D0001"
    assert dish.json()["restaurant_id"] == "R001"


def test_search_filters_and_closed_restaurants(client: TestClient) -> None:
    closed = client.get("/api/restaurants", params={"is_open": False, "limit": 50})
    assert closed.status_code == 200
    assert closed.json()["total"] == 9
    assert all(item["is_open"] is False for item in closed.json()["items"])

    jain_search = client.get(
        "/api/restaurants/search",
        params={
            "city": "Bengaluru",
            "diet": "jain",
            "exclude_allergens": ["peanut", "dairy"],
            "max_price": 400,
            "is_open": True,
            "limit": 10,
        },
    )
    assert jain_search.status_code == 200
    items = jain_search.json()["items"]
    assert len(items) > 0
    for item in items:
        assert item["city"] == "Bengaluru"
        assert item["is_open"] is True
        assert item["dish"]["veg_type"] == "veg"
        assert item["dish"]["jain_friendly"] is True
        assert item["dish"]["price"] <= 400
        assert "peanut" not in item["dish"]["allergens"]
        assert "dairy" not in item["dish"]["allergens"]
        assert item["estimated_eta_minutes"] is not None
