from collections.abc import Generator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.main import app
from app.services.seed_service import seed_catalog

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DB_NAME = "twiggy_genie_test"


def _build_test_db_url() -> str:
    base, _sep, _name = settings.database_url.rpartition("/")
    return f"{base}/{TEST_DB_NAME}"


def _ensure_test_database(test_url: str) -> None:
    admin_url = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(admin_url, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB_NAME,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{TEST_DB_NAME}"')


@pytest.fixture(scope="session")
def test_engine():  # type: ignore[no-untyped-def]
    test_url = _build_test_db_url()
    _ensure_test_database(test_url)

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_url)

    # Override settings.database_url during migration & seeding
    prev_url = settings.database_url
    settings.database_url = test_url
    try:
        command.upgrade(alembic_cfg, "head")
        engine = create_engine(test_url, pool_pre_ping=True)
        with Session(engine) as session:
            seed_catalog(session)
        yield engine
        engine.dispose()
    finally:
        settings.database_url = prev_url


@pytest.fixture()
def db_session(test_engine) -> Generator[Session, None, None]:  # type: ignore[no-untyped-def]
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
