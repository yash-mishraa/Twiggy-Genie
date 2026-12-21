from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


def test_eval_token_creates_isolated_user_and_authenticates(
    client: TestClient,
) -> None:
    resp1 = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )
    assert resp1.status_code == 200
    token1 = resp1.json()["token"]
    assert isinstance(token1, str) and len(token1) > 20

    resp2 = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": ["dairy"], "city": "Mumbai", "budget": 800},
    )
    assert resp2.status_code == 200
    token2 = resp2.json()["token"]
    assert token1 != token2

    p1 = client.get("/api/me/profile", headers={"Authorization": f"Bearer {token1}"})
    p2 = client.get("/api/me/profile", headers={"Authorization": f"Bearer {token2}"})
    assert p1.status_code == 200 and p2.status_code == 200
    assert p1.json()["user_id"] != p2.json()["user_id"]
    assert p1.json()["diet"] == "veg"
    assert p1.json()["allergens"] == ["peanut"]
    assert p1.json()["default_budget"] == 500
    assert p2.json()["diet"] == "jain"


def test_invalid_and_missing_tokens_rejected(client: TestClient) -> None:
    assert client.get("/api/me/profile").status_code == 401
    assert (
        client.get("/api/me/profile", headers={"Authorization": "Bearer bogus-token"}).status_code
        == 401
    )


def test_disabled_user_rejected(client: TestClient, db_session: Session) -> None:
    resp = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Delhi", "budget": 400},
    )
    token = resp.json()["token"]
    profile = client.get("/api/me/profile", headers={"Authorization": f"Bearer {token}"}).json()

    user = db_session.scalar(select(User).where(User.id == profile["user_id"]))
    assert user is not None
    user.is_active = False
    db_session.flush()

    blocked = client.get("/api/me/profile", headers={"Authorization": f"Bearer {token}"})
    assert blocked.status_code == 403


def test_invalid_eval_profile_rejected(client: TestClient) -> None:
    bad_city = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Gotham", "budget": 500},
    )
    assert bad_city.status_code == 422

    bad_allergen = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["kryptonite"], "city": "Bengaluru", "budget": 500},
    )
    assert bad_allergen.status_code == 422

    bad_budget = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": -10},
    )
    assert bad_budget.status_code == 422


def test_register_login_and_token_rotation(client: TestClient) -> None:
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "user@example.com",
            "password": "strongpassword123",
            "diet": "eggetarian",
            "allergens": ["soy"],
            "city": "Pune",
            "default_budget": 600,
        },
    )
    assert reg.status_code == 201
    reg_token = reg.json()["token"]

    login = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "strongpassword123"},
    )
    assert login.status_code == 200
    login_token = login.json()["token"]

    rotated = client.post(
        "/api/auth/rotate",
        headers={"Authorization": f"Bearer {login_token}"},
    )
    assert rotated.status_code == 200
    new_token = rotated.json()["token"]

    # Old rotated token is revoked; new token and earlier register token work
    assert (
        client.get(
            "/api/me/profile", headers={"Authorization": f"Bearer {login_token}"}
        ).status_code
        == 401
    )
    assert (
        client.get("/api/me/profile", headers={"Authorization": f"Bearer {new_token}"}).status_code
        == 200
    )
    assert (
        client.get("/api/me/profile", headers={"Authorization": f"Bearer {reg_token}"}).status_code
        == 200
    )
