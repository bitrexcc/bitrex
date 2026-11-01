"""Integration tests: administration, authorization and the audit trail.

Authorization is enforced by the backend for every ``/api/admin/*`` request; these tests call the
endpoints directly as a normal user, which is what a hostile client would do.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from tests.conftest import auth_headers, instrument_id, promote_to_admin, register


@pytest.fixture
def admin(client: TestClient, engine: Engine) -> dict[str, Any]:
    user = register(client, "admin@example.com")
    promote_to_admin(engine, str(user["id"]))
    return {"user": user, "headers": auth_headers(client, "admin@example.com")}


@pytest.fixture
def trader(client: TestClient) -> dict[str, Any]:
    user = register(client, "trader@example.com")
    return {"user": user, "headers": auth_headers(client, "trader@example.com")}


def test_admin_endpoints_reject_non_admins(client: TestClient, trader: dict[str, Any]) -> None:
    for path in (
        "/api/admin/users",
        "/api/admin/events",
        "/api/admin/orders",
        "/api/admin/positions",
        "/api/admin/trades",
        "/api/admin/trades/stats",
        "/api/admin/system/status",
        "/api/admin/system/errors",
        "/api/admin/feature-flags",
        "/api/admin/actions",
    ):
        response = client.get(path, headers=trader["headers"])
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "ADMIN_REQUIRED", path

    anonymous = client.get("/api/admin/users")
    assert anonymous.status_code == 401


def test_admin_can_list_users_with_balance_summaries(
    client: TestClient, admin: dict[str, Any], trader: dict[str, Any]
) -> None:
    response = client.get("/api/admin/users", headers=admin["headers"])
    assert response.status_code == 200, response.text
    emails = {row["email"] for row in response.json()["data"]}
    assert {"admin@example.com", "trader@example.com"} <= emails

    detail = client.get(f"/api/admin/users/{trader['user']['id']}", headers=admin["headers"])
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["email"] == "trader@example.com"
    assert body["openPositionCount"] == 0
    assert body["blockedAt"] is None

    missing = client.get(
        "/api/admin/users/00000000-0000-0000-0000-000000000000", headers=admin["headers"]
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


def test_blocking_a_user_is_audited_and_stops_trading(
    client: TestClient, admin: dict[str, Any], trader: dict[str, Any], engine: Engine
) -> None:
    block = client.post(
        f"/api/admin/users/{trader['user']['id']}/block",
        headers={**admin["headers"], "Idempotency-Key": "block-user-key-1"},
        json={"reason": "abusive behaviour in paper trading"},
    )
    assert block.status_code == 200, block.text
    assert block.json()["status"] == "BLOCKED"
    assert block.json()["blockedReason"] == "abusive behaviour in paper trading"

    with engine.begin() as connection:
        audit = connection.execute(
            text(
                "SELECT action, target_type, outcome, reason FROM admin_actions "
                "WHERE target_id = :target"
            ),
            {"target": trader["user"]["id"]},
        ).one()
    assert audit.action == "user.block"
    assert audit.target_type == "USER"
    assert audit.outcome == "SUCCESS"
    assert audit.reason

    # Blocking revokes every live session immediately.
    revoked = client.get("/api/account/balance", headers=trader["headers"])
    assert revoked.status_code == 401
    assert revoked.json()["error"]["code"] == "INVALID_TOKEN"

    # And the account cannot obtain a new session or place orders.
    relogin = client.post(
        "/api/auth/login",
        json={"email": "trader@example.com", "password": "correct horse battery staple"},
    )
    assert relogin.status_code == 403
    assert relogin.json()["error"]["code"] == "ACCOUNT_BLOCKED"

    with engine.begin() as connection:
        order_count = connection.execute(text("SELECT count(*) FROM orders")).scalar_one()
    assert order_count == 0, "a blocked account must not be able to trade"

    unblock = client.post(
        f"/api/admin/users/{trader['user']['id']}/unblock",
        headers={**admin["headers"], "Idempotency-Key": "unblock-user-key-1"},
        json={"reason": "appeal accepted"},
    )
    assert unblock.status_code == 200, unblock.text
    assert unblock.json()["status"] == "ACTIVE"

    fresh_headers = auth_headers(client, "trader@example.com")
    assert client.get("/api/account/balance", headers=fresh_headers).status_code == 200


def test_admin_cannot_block_themselves(
    client: TestClient, admin: dict[str, Any], engine: Engine
) -> None:
    response = client.post(
        f"/api/admin/users/{admin['user']['id']}/block",
        headers={**admin["headers"], "Idempotency-Key": "self-block-key-1"},
        json={"reason": "testing the self-block guard"},
    )
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "FORBIDDEN"

    with engine.begin() as connection:
        outcome = connection.execute(
            text("SELECT outcome FROM admin_actions WHERE action = 'user.block'")
        ).scalar_one_or_none()
    assert outcome == "DENIED", "a refused admin action is still audited"


def test_feature_flags_can_be_read_and_changed_with_an_audit_row(
    client: TestClient, admin: dict[str, Any], engine: Engine
) -> None:
    listing = client.get("/api/admin/feature-flags", headers=admin["headers"])
    assert listing.status_code == 200, listing.text
    flags = listing.json()["data"]
    assert flags, "the migration must seed database-backed feature flags"

    flag = flags[0]
    toggled = client.patch(
        f"/api/admin/feature-flags/{flag['key']}",
        headers={**admin["headers"], "Idempotency-Key": "flag-toggle-1"},
        json={"enabled": not flag["enabled"], "reason": "exercise the audited toggle"},
    )
    assert toggled.status_code == 200, toggled.text
    assert toggled.json()["enabled"] is (not flag["enabled"])

    with engine.begin() as connection:
        audit = connection.execute(
            text("SELECT action FROM admin_actions WHERE target_type = 'FEATURE_FLAG'")
        ).all()
    assert audit, "a flag change must be audited"

    # Restore the seeded default so other tests see reference data unchanged.
    restored = client.patch(
        f"/api/admin/feature-flags/{flag['key']}",
        headers={**admin["headers"], "Idempotency-Key": "flag-toggle-2"},
        json={"enabled": flag["enabled"], "reason": "restore the seeded default"},
    )
    assert restored.status_code == 200
    assert restored.json()["enabled"] is flag["enabled"]


def test_events_are_persisted_with_monotonic_aggregate_versions(
    client: TestClient, admin: dict[str, Any], trader: dict[str, Any], engine: Engine
) -> None:
    placed = client.post(
        "/api/orders",
        headers={**trader["headers"], "Idempotency-Key": "event-order-key-1"},
        json={
            "clientOrderId": "event-order",
            "instrumentId": instrument_id(engine, "BTCUSDT"),
            "type": "MARKET",
            "side": "BUY",
            "quantity": "0.010",
            "leverage": 5,
        },
    )
    assert placed.status_code == 201, placed.text
    order_id = placed.json()["id"]

    response = client.get(
        "/api/admin/events",
        headers=admin["headers"],
        params={"aggregateType": "ORDER", "aggregateId": order_id},
    )
    assert response.status_code == 200, response.text
    events = response.json()["data"]
    assert events, "every state transition must emit a persisted domain event"

    # The admin feed is newest first; replay order is per-aggregate version.
    versions = sorted(event["aggregateVersion"] for event in events)
    assert versions == list(range(1, len(versions) + 1))
    assert {event["eventType"] for event in events} >= {
        "order.created.v1",
        "order.filled.v1",
    }
    sequences = [event["sequence"] for event in events]
    assert sequences == sorted(sequences, reverse=True)
    assert all(event["schemaVersion"] >= 1 for event in events)
    assert all(event["aggregateId"] == order_id for event in events)

    with engine.begin() as connection:
        rows = connection.execute(
            text(
                "SELECT aggregate_version, event_id FROM events "
                "WHERE aggregate_type = 'ORDER' AND aggregate_id = :id "
                "ORDER BY aggregate_version"
            ),
            {"id": order_id},
        ).all()
    assert [row[0] for row in rows] == sorted(row[0] for row in rows)
    assert all(row[1] is not None for row in rows)


def test_system_status_and_trade_stats(
    client: TestClient, admin: dict[str, Any], trader: dict[str, Any], engine: Engine
) -> None:
    client.post(
        "/api/orders",
        headers={**trader["headers"], "Idempotency-Key": "stats-order-key-1"},
        json={
            "clientOrderId": "stats-order",
            "instrumentId": instrument_id(engine, "BTCUSDT"),
            "type": "MARKET",
            "side": "BUY",
            "quantity": "0.010",
            "leverage": 5,
        },
    )

    status = client.get("/api/admin/system/status", headers=admin["headers"])
    assert status.status_code == 200, status.text
    body = status.json()
    assert body["database"]["status"] == "OK"
    assert body["marketData"]["provider"] == "simulation"
    assert body["appVersion"]

    stats = client.get("/api/admin/trades/stats", headers=admin["headers"])
    assert stats.status_code == 200, stats.text
    assert stats.json()["totalFills"] >= 1
    assert int(stats.json()["openPositions"]) == 1

    actions = client.get("/api/admin/actions", headers=admin["headers"])
    assert actions.status_code == 200
