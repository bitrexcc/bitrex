"""Integration tests: order placement, execution, positions and ledger accounting.

The market data adapter is the deterministic simulation provider (ADR-0014): prices come from
configuration, never from the network, so every assertion is reproducible.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError
from tests.conftest import auth_headers, instrument_id, register


@pytest.fixture
def trader(client: TestClient, engine: Engine) -> dict[str, Any]:
    user = register(client, "trader@example.com")
    return {
        "user": user,
        "headers": auth_headers(client, "trader@example.com"),
        "instrument_id": instrument_id(engine, "BTCUSDT"),
    }


def place_market_order(
    client: TestClient,
    trader: dict[str, Any],
    *,
    quantity: str = "0.010",
    side: str = "BUY",
    leverage: int = 5,
    idempotency_key: str | None = None,
    reduce_only: bool = False,
    send_leverage: bool = True,
    client_order_id: str | None = None,
) -> Any:
    headers = dict(trader["headers"])
    headers["Idempotency-Key"] = idempotency_key or f"key-{uuid4()}"
    body: dict[str, Any] = {
        "clientOrderId": client_order_id or f"t-{side.lower()}-{uuid4().hex[:8]}",
        "instrumentId": trader["instrument_id"],
        "type": "MARKET",
        "side": side,
        "quantity": quantity,
        "marginMode": "ISOLATED",
        "reduceOnly": reduce_only,
    }
    if send_leverage:
        body["leverage"] = leverage
    return client.post("/api/orders", headers=headers, json=body)


def balance_of(client: TestClient, trader: dict[str, Any]) -> dict[str, Any]:
    response = client.get("/api/account/balance", headers=trader["headers"])
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def ledger_is_balanced(engine: Engine) -> bool:
    with engine.begin() as connection:
        unbalanced = connection.execute(
            text(
                "SELECT transaction_id FROM ledger_entries "
                "GROUP BY transaction_id HAVING SUM(amount) <> 0"
            )
        ).all()
    return not unbalanced


def test_market_order_fills_opens_a_position_and_reserves_margin(
    client: TestClient, trader: dict[str, Any], engine: Engine
) -> None:
    response = place_market_order(client, trader)
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["status"] == "FILLED"
    assert order["type"] == "MARKET"
    assert Decimal(order["filledQuantity"]) == Decimal("0.010")
    assert order["averageFillPrice"] is not None

    positions = client.get("/api/positions", headers=trader["headers"]).json()["data"]
    assert len(positions) == 1
    position = positions[0]
    assert position["side"] == "LONG"
    assert position["status"] == "OPEN"
    assert Decimal(position["quantity"]) == Decimal("0.01000000")
    assert Decimal(position["isolatedMargin"]) > 0
    # 5x leverage: initial margin is one fifth of notional (within money quantisation).
    expected_margin = Decimal(position["quantity"]) * Decimal(position["entryPrice"]) / 5
    assert abs(Decimal(position["isolatedMargin"]) - expected_margin) <= Decimal("0.01")
    assert position["liquidationPrice"] is not None

    balance = balance_of(client, trader)
    assert Decimal(balance["reservedMargin"]) == Decimal(position["isolatedMargin"])
    assert Decimal(balance["collateralBalance"]) < Decimal("10000")

    trades = client.get("/api/trades", headers=trader["headers"]).json()["data"]
    assert len(trades) == 1
    assert Decimal(trades[0]["fee"]) > 0
    assert trades[0]["liquidityRole"] == "TAKER"

    with engine.begin() as connection:
        entry_types = {
            row[0]
            for row in connection.execute(text("SELECT entry_type FROM ledger_entries")).all()
        }
    assert {"INITIAL_GRANT", "MARGIN_RESERVE", "FEE"} <= entry_types
    assert ledger_is_balanced(engine)


def test_limit_order_rests_then_can_be_canceled(client: TestClient, trader: dict[str, Any]) -> None:
    instruments = client.get("/api/market/instruments", headers=trader["headers"]).json()["data"]
    instrument = next(item for item in instruments if item["id"] == trader["instrument_id"])
    prices = client.get(
        "/api/market/prices",
        headers=trader["headers"],
        params={"instrumentIds": trader["instrument_id"]},
    ).json()["data"]
    last_price = Decimal(prices[0]["lastPrice"])
    tick = Decimal(instrument["priceTickSize"])
    far_below = str(((last_price / 2) / tick).to_integral_value() * tick)
    response = client.post(
        "/api/orders",
        headers={**trader["headers"], "Idempotency-Key": f"resting-{uuid4()}"},
        json={
            "clientOrderId": "resting-bid",
            "instrumentId": trader["instrument_id"],
            "type": "LIMIT",
            "side": "BUY",
            "quantity": "0.010",
            "price": far_below,
            "leverage": 5,
        },
    )
    assert response.status_code == 201, response.text
    order = response.json()
    assert order["status"] == "OPEN"
    assert Decimal(order["filledQuantity"]) == Decimal(0)

    canceled = client.delete(f"/api/orders/{order['id']}", headers=trader["headers"])
    assert canceled.status_code == 200, canceled.text
    assert canceled.json()["status"] == "CANCELED"
    assert canceled.json()["canceledAt"] is not None

    # Cancelling twice is documented as idempotent.
    again = client.delete(f"/api/orders/{order['id']}", headers=trader["headers"])
    assert again.status_code == 200
    assert again.json()["status"] == "CANCELED"


def test_leverage_above_the_instrument_maximum_is_rejected(
    client: TestClient, trader: dict[str, Any]
) -> None:
    response = place_market_order(client, trader, leverage=500)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "INVALID_LEVERAGE"


def test_order_larger_than_free_margin_is_rejected(
    client: TestClient, trader: dict[str, Any]
) -> None:
    response = place_market_order(client, trader, quantity="50.000", leverage=10)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "INSUFFICIENT_MARGIN"
    assert client.get("/api/positions", headers=trader["headers"]).json()["data"] == []


def test_reduce_only_without_a_position_is_rejected(
    client: TestClient, trader: dict[str, Any]
) -> None:
    response = place_market_order(
        client, trader, side="SELL", reduce_only=True, send_leverage=False
    )
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "ORDER_WOULD_BE_INVALID"


def test_close_position_releases_margin_and_records_realized_pnl(
    client: TestClient, trader: dict[str, Any], engine: Engine
) -> None:
    place_market_order(client, trader)
    position = client.get("/api/positions", headers=trader["headers"]).json()["data"][0]

    response = client.post(
        f"/api/positions/{position['id']}/close",
        headers={**trader["headers"], "Idempotency-Key": f"close-{uuid4()}"},
        json={"reason": "manual close"},
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["order"]["status"] == "FILLED"
    assert result["position"]["status"] == "CLOSED"
    assert Decimal(result["position"]["quantity"]) == Decimal("0")
    assert result["fill"] is not None

    balance = balance_of(client, trader)
    assert Decimal(balance["reservedMargin"]) == Decimal("0")
    # Closing immediately after opening realises only the bid/ask slippage plus fees.
    assert Decimal(balance["collateralBalance"]) < Decimal("10000")

    with engine.begin() as connection:
        entry_types = {
            row[0]
            for row in connection.execute(text("SELECT entry_type FROM ledger_entries")).all()
        }
    assert {"MARGIN_RELEASE", "REALIZED_PNL"} <= entry_types
    assert ledger_is_balanced(engine)


def test_idempotency_key_replays_the_same_order_and_rejects_a_different_body(
    client: TestClient, trader: dict[str, Any]
) -> None:
    first = place_market_order(
        client, trader, idempotency_key="order-key-1", client_order_id="idem-1"
    )
    assert first.status_code == 201, first.text
    replay = place_market_order(
        client, trader, idempotency_key="order-key-1", client_order_id="idem-1"
    )
    assert replay.status_code == 201
    assert replay.json()["id"] == first.json()["id"]

    positions = client.get("/api/positions", headers=trader["headers"]).json()["data"]
    assert len(positions) == 1, "a replayed request must not open a second position"

    conflicting = place_market_order(
        client,
        trader,
        quantity="0.020",
        idempotency_key="order-key-1",
        client_order_id="idem-1",
    )
    assert conflicting.status_code == 409
    assert conflicting.json()["error"]["code"] == "IDEMPOTENCY_KEY_REUSED"


def test_duplicate_client_order_id_is_rejected(client: TestClient, trader: dict[str, Any]) -> None:
    body = {
        "clientOrderId": "same-id",
        "instrumentId": trader["instrument_id"],
        "type": "LIMIT",
        "side": "BUY",
        "quantity": "0.010",
        "price": "10000.00",
        "leverage": 5,
    }
    first = client.post(
        "/api/orders",
        headers={**trader["headers"], "Idempotency-Key": "dup-key-1"},
        json=body,
    )
    assert first.status_code == 201, first.text
    duplicate = client.post(
        "/api/orders",
        headers={**trader["headers"], "Idempotency-Key": "dup-key-2"},
        json=body,
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "DUPLICATE_CLIENT_ORDER_ID"


def test_ledger_rows_are_append_only_at_the_database_level(
    client: TestClient, trader: dict[str, Any], engine: Engine
) -> None:
    place_market_order(client, trader)
    with pytest.raises(DBAPIError), engine.begin() as connection:
        connection.execute(text("UPDATE ledger_entries SET amount = 0"))
    with pytest.raises(DBAPIError), engine.begin() as connection:
        connection.execute(text("DELETE FROM ledger_entries"))


def test_orders_and_trades_are_scoped_to_the_owner(
    client: TestClient, trader: dict[str, Any]
) -> None:
    place_market_order(client, trader)
    other = register(client, "other@example.com")
    other_headers = auth_headers(client, "other@example.com")
    assert client.get("/api/orders", headers=other_headers).json()["data"] == []
    assert client.get("/api/trades", headers=other_headers).json()["data"] == []
    assert other["email"] == "other@example.com"
