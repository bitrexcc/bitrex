"""Integration tests: authentication lifecycle and the ledger-backed account view.

These run against PostgreSQL with the shipped migration. They assert real behaviour (rows, money,
cookie rotation), not that mocks were called.
"""

from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.conftest import auth_headers, promote_to_admin, register


def test_registration_creates_user_account_subscription_and_initial_grant(
    client: TestClient, engine: Engine
) -> None:
    user = register(client, "new.trader@example.com")
    assert user["email"] == "new.trader@example.com"
    assert user["roles"] == ["USER"]
    assert user["status"] == "ACTIVE"

    with engine.begin() as connection:
        accounts = connection.execute(
            text(
                "SELECT account_type, asset, owner_type FROM ledger_accounts WHERE user_id = :uid"
            ),
            {"uid": user["id"]},
        ).all()
        # One ledger account per user-facing account type; balances are projections of entries.
        assert {row.account_type for row in accounts} == {
            "COLLATERAL",
            "RESERVED_MARGIN",
            "REALIZED_PNL",
        }
        assert {row.asset for row in accounts} == {"USDT"}
        assert {row.owner_type for row in accounts} == {"USER"}

        subscriptions = connection.execute(
            text("SELECT status FROM subscriptions WHERE user_id = :uid"), {"uid": user["id"]}
        ).scalar_one()
        assert subscriptions == "ACTIVE"

        grant = connection.execute(
            text(
                "SELECT entry_type, amount FROM ledger_entries "
                "WHERE account_id = (SELECT id FROM ledger_accounts "
                "WHERE user_id = :uid AND account_type = 'COLLATERAL') "
                "AND entry_type = 'INITIAL_GRANT'"
            ),
            {"uid": user["id"]},
        ).one()
        assert grant.entry_type == "INITIAL_GRANT"
        assert Decimal(grant.amount) == Decimal("10000.00000000")


def test_duplicate_email_is_rejected_without_disclosing_anything_else(client: TestClient) -> None:
    register(client, "duplicate@example.com")
    response = client.post(
        "/api/auth/register",
        json={
            "email": "duplicate@example.com",
            "password": "another long password",
            "displayName": "Someone Else",
        },
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
    assert "error" in response.json()
    assert response.json()["error"]["requestId"]


def test_login_returns_a_bearer_token_and_httponly_refresh_cookie(client: TestClient) -> None:
    register(client)
    response = client.post(
        "/api/auth/login",
        json={"email": "trader@example.com", "password": "correct horse battery staple"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["tokenType"] == "Bearer"
    assert body["expiresIn"] > 0
    assert len(body["accessToken"].split(".")) == 3

    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_wrong_password_and_unknown_email_are_indistinguishable(client: TestClient) -> None:
    register(client)
    wrong = client.post(
        "/api/auth/login",
        json={"email": "trader@example.com", "password": "wrong password entirely"},
    )
    unknown = client.post(
        "/api/auth/login",
        json={"email": "nobody@example.com", "password": "wrong password entirely"},
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_me_requires_a_valid_token(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    register(client)
    headers = auth_headers(client)
    response = client.get("/api/auth/me", headers=headers)
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "trader@example.com"


def test_refresh_rotates_the_token_and_reuse_is_rejected(client: TestClient) -> None:
    register(client)
    login_response = client.post(
        "/api/auth/login",
        json={"email": "trader@example.com", "password": "correct horse battery staple"},
    )
    old_cookie = login_response.headers["set-cookie"].split(";")[0]

    refreshed = client.post("/api/auth/refresh")
    assert refreshed.status_code == 200
    assert refreshed.json()["accessToken"]
    new_cookie = refreshed.headers["set-cookie"].split(";")[0]
    assert new_cookie != old_cookie

    replay = client.post("/api/auth/refresh", headers={"Cookie": old_cookie})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "INVALID_TOKEN"

    # Reuse detection revokes the whole session: the rotated token is dead too.
    after = client.post("/api/auth/refresh", headers={"Cookie": new_cookie})
    assert after.status_code == 401


def test_logout_revokes_the_session_and_clears_the_cookie(client: TestClient) -> None:
    register(client)
    headers = auth_headers(client)
    response = client.post("/api/auth/logout", headers=headers)
    assert response.status_code == 200
    assert response.json()["loggedOut"] is True

    # The access token is session-bound: after logout it no longer authenticates.
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_balance_is_derived_from_the_ledger(client: TestClient) -> None:
    register(client)
    headers = auth_headers(client)
    balance = client.get("/api/account/balance", headers=headers)
    assert balance.status_code == 200
    body = balance.json()
    assert body["settlementAsset"] == "USDT"
    assert Decimal(body["collateralBalance"]) == Decimal("10000.00000000")
    assert Decimal(body["reservedMargin"]) == Decimal("0")
    assert Decimal(body["equity"]) == Decimal("10000.00000000")
    assert Decimal(body["freeMargin"]) == Decimal("10000.00000000")

    ledger = client.get("/api/account/ledger", headers=headers)
    assert ledger.status_code == 200
    entries = ledger.json()["data"]
    assert len(entries) == 1
    assert entries[0]["entryType"] == "INITIAL_GRANT"
    assert Decimal(entries[0]["amount"]) == Decimal("10000.00000000")


def test_login_rate_limit_returns_429_with_retry_after(client: TestClient) -> None:
    from bitrex.application import limits

    register(client)
    limits.LOGIN_IP_LIMIT = 2
    limits.LOGIN_EMAIL_LIMIT = 2
    for _ in range(2):
        client.post(
            "/api/auth/login",
            json={"email": "trader@example.com", "password": "definitely wrong"},
        )
    response = client.post(
        "/api/auth/login",
        json={"email": "trader@example.com", "password": "definitely wrong"},
    )
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    assert response.headers["Retry-After"]


def test_promoted_admin_is_recognised_by_the_backend(client: TestClient, engine: Engine) -> None:
    user = register(client, "admin@example.com")
    promote_to_admin(engine, str(user["id"]))
    headers = auth_headers(client, "admin@example.com")
    response = client.get("/api/admin/users", headers=headers)
    assert response.status_code == 200
    assert response.json()["data"][0]["email"] == "admin@example.com"
