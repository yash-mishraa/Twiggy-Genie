from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalog import Dish, Restaurant


def _get_token(
    client: TestClient,
    *,
    diet: str,
    allergens: list[str] | None = None,
    budget: int | None = None,
    city: str = "Bengaluru",
) -> str:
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
    return str(resp.json()["token"])


def _find_dish(
    db: Session,
    *,
    is_open: bool = True,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    has_allergen: str | None = None,
    no_allergens: bool = False,
    max_price: int | None = None,
    exclude_restaurant_id: str | None = None,
) -> Dish:
    stmt = select(Dish).join(Restaurant).where(Restaurant.is_open.is_(is_open))
    if veg_type is not None:
        stmt = stmt.where(Dish.veg_type == veg_type)
    if jain_friendly is not None:
        stmt = stmt.where(Dish.jain_friendly.is_(jain_friendly))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if exclude_restaurant_id is not None:
        stmt = stmt.where(Dish.restaurant_id != exclude_restaurant_id)
    for dish in db.scalars(stmt).all():
        if no_allergens and dish.allergens:
            continue
        if has_allergen is not None and has_allergen not in dish.allergens:
            continue
        return dish
    raise AssertionError("No matching dish found in seeded dataset")


def test_diet_guardrails(client: TestClient, db_session: Session) -> None:
    veg_dish = _find_dish(db_session, veg_type="veg", jain_friendly=False, no_allergens=True)
    jain_dish = _find_dish(db_session, veg_type="veg", jain_friendly=True, no_allergens=True)
    egg_dish = _find_dish(db_session, veg_type="egg")
    nonveg_dish = _find_dish(db_session, veg_type="nonveg")

    # Veg rejects egg and nonveg
    veg_tok = _get_token(client, diet="veg")
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": egg_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {veg_tok}"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": nonveg_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {veg_tok}"},
        ).status_code
        == 422
    )

    # Eggetarian accepts egg, rejects nonveg
    egg_tok = _get_token(client, diet="eggetarian")
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": egg_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {egg_tok}"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": nonveg_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {egg_tok}"},
        ).status_code
        == 422
    )

    # Jain rejects non-jain veg, accepts jain-friendly
    jain_tok = _get_token(client, diet="jain")
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": veg_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {jain_tok}"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": jain_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {jain_tok}"},
        ).status_code
        == 200
    )


def test_allergen_guardrails(client: TestClient, db_session: Session) -> None:
    peanut_dish = _find_dish(db_session, veg_type="veg", has_allergen="peanut")
    dairy_dish = _find_dish(db_session, veg_type="veg", has_allergen="dairy")

    peanut_tok = _get_token(client, diet="nonveg", allergens=["peanut"])
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": peanut_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {peanut_tok}"},
        ).status_code
        == 422
    )

    dairy_tok = _get_token(client, diet="nonveg", allergens=["dairy"])
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": dairy_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {dairy_tok}"},
        ).status_code
        == 422
    )

    multi_tok = _get_token(client, diet="nonveg", allergens=["peanut", "dairy"])
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": peanut_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {multi_tok}"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/cart/items",
            json={"dish_id": dairy_dish.id, "quantity": 1},
            headers={"Authorization": f"Bearer {multi_tok}"},
        ).status_code
        == 422
    )


def test_cart_operations_single_restaurant_closed_and_isolation(
    client: TestClient, db_session: Session
) -> None:
    dish1 = _find_dish(db_session, veg_type="veg", no_allergens=True, max_price=300)
    dish2 = _find_dish(
        db_session,
        veg_type="veg",
        no_allergens=True,
        exclude_restaurant_id=dish1.restaurant_id,
    )
    closed_dish = _find_dish(db_session, is_open=False, veg_type="veg", no_allergens=True)

    tok_a = _get_token(client, diet="nonveg", budget=2000)
    tok_b = _get_token(client, diet="nonveg", budget=2000)
    h_a = {"Authorization": f"Bearer {tok_a}"}
    h_b = {"Authorization": f"Bearer {tok_b}"}

    # Closed restaurant rejected
    assert (
        client.post("/api/cart/items", json={"dish_id": closed_dish.id}, headers=h_a).status_code
        == 422
    )

    # Invalid dish rejected
    assert (
        client.post("/api/cart/items", json={"dish_id": "D9999"}, headers=h_a).status_code == 404
    )

    # Add item and verify total & duplicate quantity increment
    r1 = client.post("/api/cart/items", json={"dish_id": dish1.id, "quantity": 2}, headers=h_a)
    assert r1.status_code == 200
    assert r1.json()["total_amount"] == dish1.price * 2
    item_id = r1.json()["items"][0]["id"]

    r2 = client.patch(f"/api/cart/items/{item_id}", json={"quantity": 3}, headers=h_a)
    assert r2.status_code == 200
    assert r2.json()["total_amount"] == dish1.price * 3

    # Cross-user cart isolation: User B has empty cart and cannot modify User A's item
    assert client.get("/api/cart", headers=h_b).json()["items"] == []
    assert (
        client.patch(f"/api/cart/items/{item_id}", json={"quantity": 1}, headers=h_b).status_code
        == 404
    )

    # Single-restaurant restriction
    conflict = client.post(
        "/api/cart/items", json={"dish_id": dish2.id, "quantity": 1}, headers=h_a
    )
    assert conflict.status_code == 409

    replaced = client.post(
        "/api/cart/items",
        json={"dish_id": dish2.id, "quantity": 1, "replace_cart": True},
        headers=h_a,
    )
    assert replaced.status_code == 200
    assert replaced.json()["restaurant_id"] == dish2.restaurant_id
    assert replaced.json()["total_amount"] == dish2.price
