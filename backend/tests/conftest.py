"""Shared test fixtures.

Persistence tests run against **real PostgreSQL** with the real Alembic migration, as required by
ADR-0006: the schema depends on ``NUMERIC``, ``JSONB``, ``TIMESTAMPTZ``, partial indexes and triggers,
so SQLite would prove nothing.

The database URL comes from ``BITREX_TEST_DATABASE_URL`` and defaults to a local ``bitrex_test``
database. Reference data (roles, plans, flags, instruments) is seeded by the migration and preserved
between tests; only user-generated rows are truncated.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from bitrex.infrastructure.configuration.settings import Settings
from bitrex.presentation.app import create_app

BACKEND_ROOT = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get(
    "BITREX_TEST_DATABASE_URL",
    "postgresql+psycopg://bitrex:bitrex_local_dev@localhost:5432/bitrex_test",
)

#: User-generated tables only. Reference data seeded by the migration is deliberately preserved.
_MUTABLE_TABLES = (
    "idempotency_keys",
    "error_logs",
    "admin_actions",
    "events",
    "fills",
    "positions",
    "orders",
    "ledger_entries",
    "ledger_balances",
    "ledger_transactions",
    "ledger_accounts",
    "subscriptions",
    "refresh_tokens",
    "sessions",
    "user_roles",
    "users",
)


@pytest.fixture(scope="session")
def database_url() -> str:
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> Iterator[None]:
    """Create a clean schema by running the real migration once per session."""

    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    engine.dispose()
    yield


@pytest.fixture(scope="session")
def reference_snapshot(migrated_database: None, database_url: str) -> dict[str, list[Any]]:
    """Capture the seeded feature flags and plan grants before any test truncates.

    ``TRUNCATE users CASCADE`` necessarily removes ``feature_flags`` (its ``updated_by`` column
    references ``users``), so the seeded reference rows are restored after each truncate rather than
    duplicated here as literals.
    """

    engine = create_engine(database_url)
    with engine.begin() as connection:
        flags = connection.execute(
            text(
                "SELECT key, description, default_enabled, enabled, created_at, updated_at "
                "FROM feature_flags"
            )
        ).all()
        grants = connection.execute(
            text("SELECT plan_id, feature_key, limit_value, limit_unit FROM plan_features")
        ).all()
    engine.dispose()
    assert flags, "the migration must seed feature flags"
    return {"flags": list(flags), "grants": list(grants)}


@pytest.fixture(autouse=True)
def clean_database(request: pytest.FixtureRequest) -> Iterator[None]:
    """Give every persistence test a clean slate. Unit tests never touch the database."""

    if "integration" not in str(request.node.path):
        yield
        return

    request.getfixturevalue("migrated_database")
    snapshot = request.getfixturevalue("reference_snapshot")
    database_url: str = request.getfixturevalue("database_url")
    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {', '.join(_MUTABLE_TABLES)} RESTART IDENTITY CASCADE"))
        for flag in snapshot["flags"]:
            connection.execute(
                text(
                    "INSERT INTO feature_flags "
                    "(key, description, default_enabled, enabled, created_at, updated_at, updated_by) "
                    "VALUES (:key, :description, :default_enabled, :enabled, :created_at, "
                    ":updated_at, NULL) ON CONFLICT (key) DO NOTHING"
                ),
                flag._mapping,
            )
        for grant in snapshot["grants"]:
            connection.execute(
                text(
                    "INSERT INTO plan_features "
                    "(plan_id, feature_key, limit_value, limit_unit) "
                    "VALUES (:plan_id, :feature_key, :limit_value, :limit_unit) "
                    "ON CONFLICT (plan_id, feature_key) DO NOTHING"
                ),
                grant._mapping,
            )
    engine.dispose()
    yield


@pytest.fixture(autouse=True)
def relaxed_rate_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep functional tests focused: rate limiting has its own test."""

    from bitrex.application import limits

    for name in (
        "REGISTER_IP_LIMIT",
        "LOGIN_IP_LIMIT",
        "LOGIN_EMAIL_LIMIT",
        "REFRESH_LIMIT",
        "ORDER_LIMIT",
    ):
        monkeypatch.setattr(limits, name, 100_000)


@pytest.fixture
def settings(database_url: str) -> Settings:
    return Settings(
        env="test",
        database_url=database_url,
        jwt_secret="test-only-jwt-secret-not-used-outside-tests",
        session_ip_hash_secret="test-only-ip-hash-secret",
        refresh_cookie_secure=False,
        trading_loop_interval_seconds=0,
        market_data_provider="simulation",
        bootstrap_initial_balance=Decimal("10000.00000000"),
        simulation_prices="BTCUSDT=65000.00,ETHUSDT=3200.00,SOLUSDT=150.00",
        slippage_bps=Decimal("5"),
        taker_fee_bps=Decimal("5"),
        maker_fee_bps=Decimal("2"),
        maintenance_margin_rate=Decimal("0.005"),
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    engine = create_engine(database_url)
    yield engine
    engine.dispose()


def register(client: TestClient, email: str = "trader@example.com") -> dict[str, Any]:
    response = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "password": "correct horse battery staple",
            "displayName": "Trader One",
        },
    )
    assert response.status_code == 201, response.text
    user: dict[str, Any] = response.json()["user"]
    return user


def login(client: TestClient, email: str = "trader@example.com") -> str:
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": "correct horse battery staple"},
    )
    assert response.status_code == 200, response.text
    token: str = response.json()["accessToken"]
    return token


def auth_headers(client: TestClient, email: str = "trader@example.com") -> dict[str, str]:
    token = login(client, email)
    return {"Authorization": f"Bearer {token}"}


def promote_to_admin(engine: Engine, user_id: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO user_roles (user_id, role_id, granted_at) "
                "SELECT :user_id, id, now() FROM roles WHERE code = 'ADMIN' "
                "ON CONFLICT (user_id, role_id) DO UPDATE SET revoked_at = NULL"
            ),
            {"user_id": user_id},
        )


def instrument_id(engine: Engine, symbol: str = "BTCUSDT") -> str:
    with engine.begin() as connection:
        return str(
            connection.execute(
                text("SELECT id FROM instruments WHERE symbol = :symbol"),
                {"symbol": symbol},
            ).scalar_one()
        )
