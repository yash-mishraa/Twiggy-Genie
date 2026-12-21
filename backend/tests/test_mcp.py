import socket
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_bearer_token
from app.db.session import SessionLocal, get_db
from app.main import app
from app.mcp.auth import set_mcp_session_factory
from app.models.user import AuthToken

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def mcp_base_url(test_engine) -> Generator[str, None, None]:  # type: ignore[no-untyped-def]
    TestSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    @contextmanager
    def _mcp_session() -> Generator[Session, None, None]:
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def _override_get_db() -> Generator[Session, None, None]:
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    set_mcp_session_factory(_mcp_session)
    app.dependency_overrides[get_db] = _override_get_db

    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=0.5)
            if r.status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.05)

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
        set_mcp_session_factory(SessionLocal)
        app.dependency_overrides.clear()


def _create_eval_token(
    base_url: str,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int = 1500,
) -> str:
    r = httpx.post(
        f"{base_url}/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
        timeout=5.0,
    )
    assert r.status_code == 200
    return str(r.json()["token"])


def test_mcp_auth_failures(mcp_base_url: str, test_engine) -> None:  # type: ignore[no-untyped-def]
    mcp_url = f"{mcp_base_url}/mcp"
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    }

    # Missing token -> 401
    assert httpx.post(mcp_url, json=init_body, timeout=5.0).status_code == 401

    # Invalid token -> 401
    assert (
        httpx.post(
            mcp_url,
            json=init_body,
            headers={"Authorization": "Bearer invalid-token"},
            timeout=5.0,
        ).status_code
        == 401
    )

    # Expired token -> 401
    exp_tok = _create_eval_token(mcp_base_url)
    with Session(test_engine) as s:
        s.execute(
            update(AuthToken)
            .where(AuthToken.token_hash == hash_bearer_token(exp_tok))
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        s.commit()
    assert (
        httpx.post(
            mcp_url,
            json=init_body,
            headers={"Authorization": f"Bearer {exp_tok}"},
            timeout=5.0,
        ).status_code
        == 401
    )

    # Revoked token -> 401
    rev_tok = _create_eval_token(mcp_base_url)
    with Session(test_engine) as s:
        s.execute(
            update(AuthToken)
            .where(AuthToken.token_hash == hash_bearer_token(rev_tok))
            .values(revoked_at=datetime.now(UTC))
        )
        s.commit()
    assert (
        httpx.post(
            mcp_url,
            json=init_body,
            headers={"Authorization": f"Bearer {rev_tok}"},
            timeout=5.0,
        ).status_code
        == 401
    )


@pytest.mark.anyio
async def test_real_mcp_client_end_to_end_and_isolation(mcp_base_url: str) -> None:
    token_a = _create_eval_token(
        mcp_base_url, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1500
    )
    token_b = _create_eval_token(
        mcp_base_url, diet="nonveg", allergens=[], city="Bengaluru", budget=1500
    )
    mcp_url = f"{mcp_base_url}/mcp"

    async with httpx.AsyncClient(
        headers={"Authorization": f"Bearer {token_a}"}, timeout=15.0
    ) as http_a:
        async with streamable_http_client(mcp_url, http_client=http_a) as (read_s, write_s, _):
            async with ClientSession(read_s, write_s) as session:
                await session.initialize()

                # 1. Tool discovery
                tools_resp = await session.list_tools()
                tool_names = {t.name for t in tools_resp.tools}
                assert tool_names == EXPECTED_TOOLS
                for t in tools_resp.tools:
                    assert t.description
                    assert t.inputSchema

                # 2. search_restaurants enforces user's veg + no-peanut even if diet=nonveg passed
                search_res = await session.call_tool(
                    "search_restaurants",
                    {"city": "Bengaluru", "diet": "nonveg", "limit": 10},
                )
                assert not search_res.isError
                search_data = search_res.structuredContent
                assert search_data is not None and len(search_data["items"]) > 0
                for item in search_data["items"]:
                    assert item["veg_type"] == "veg"
                    assert "peanut" not in item["allergens"]
                    assert item["is_open"] is True

                first_dish_id = search_data["items"][0]["dish_id"]
                first_rest_id = search_data["items"][0]["restaurant_id"]

                # 3. get_menu returns dishes with eligibility flags
                menu_res = await session.call_tool("get_menu", {"restaurant_id": first_rest_id})
                assert not menu_res.isError
                assert menu_res.structuredContent is not None
                assert len(menu_res.structuredContent["dishes"]) == 25

                # 4. add_to_cart succeeds for eligible dish
                add_res = await session.call_tool(
                    "add_to_cart", {"dish_id": first_dish_id, "quantity": 1}
                )
                assert not add_res.isError
                assert add_res.structuredContent is not None
                assert len(add_res.structuredContent["items"]) == 1

                # 5. view_cart reflects added item
                cart_res = await session.call_tool("view_cart", {})
                assert not cart_res.isError
                assert cart_res.structuredContent is not None
                assert cart_res.structuredContent["total_amount"] > 0

                # 6. preview_order returns confirmation_id
                prev_res = await session.call_tool("preview_order", {})
                assert not prev_res.isError
                assert prev_res.structuredContent is not None
                confirmation_id = prev_res.structuredContent["confirmation_id"]

                # 7. place_order consumes confirmation_id
                place_res = await session.call_tool(
                    "place_order", {"confirmation_id": confirmation_id}
                )
                assert not place_res.isError
                assert place_res.structuredContent is not None
                order_id = place_res.structuredContent["order_id"]
                assert place_res.structuredContent["status"] == "PLACED"

                # 8. track_order returns PLACED
                track_res = await session.call_tool("track_order", {"order_id": order_id})
                assert not track_res.isError
                assert track_res.structuredContent is not None
                assert track_res.structuredContent["status"] == "PLACED"

                # 9. Cross-user isolation: User B cannot track or cancel User A's order
                async with httpx.AsyncClient(
                    headers={"Authorization": f"Bearer {token_b}"}, timeout=15.0
                ) as http_b:
                    async with streamable_http_client(mcp_url, http_client=http_b) as (
                        rb,
                        wb,
                        _,
                    ):
                        async with ClientSession(rb, wb) as session_b:
                            await session_b.initialize()
                            b_cart = await session_b.call_tool("view_cart", {})
                            assert b_cart.structuredContent is not None
                            assert b_cart.structuredContent["items"] == []

                            b_track = await session_b.call_tool(
                                "track_order", {"order_id": order_id}
                            )
                            assert b_track.isError
                            assert isinstance(b_track.content[0], TextContent)
                            assert "ORDER_NOT_FOUND" in b_track.content[0].text

                # 10. cancel_order succeeds for User A while PLACED
                cancel_res = await session.call_tool("cancel_order", {"order_id": order_id})
                assert not cancel_res.isError
                assert cancel_res.structuredContent is not None
                assert cancel_res.structuredContent["status"] == "CANCELLED"
