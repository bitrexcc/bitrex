"""HTTP surface tests over an in-process ASGI transport (no network, no database).

Covers the documented ``GET /api/plans`` response, the correlation-ID contract, the uniform error
envelope, strict query-parameter handling, and the 404/405 mappings.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest

from bitrex.presentation.app import create_app
from bitrex.presentation.middleware import CORRELATION_HEADER

DOCUMENTED_PLANS_RESPONSE = {
    "plans": [
        {
            "planId": "free",
            "name": "Free",
            "description": "All currently implemented features.",
            "priceMonthly": "0.00",
            "currency": "USD",
            "features": ["trading.place_order", "trading.close_position", "admin.access"],
            "isDefault": True,
            "active": True,
        }
    ]
}


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as http:
        yield http


async def test_plans_matches_the_documented_contract(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/plans")

    assert response.status_code == 200
    assert response.json() == DOCUMENTED_PLANS_RESPONSE
    # Money is a JSON string, never a JSON number (docs/API.md section 2.6).
    assert isinstance(response.json()["plans"][0]["priceMonthly"], str)


async def test_correlation_id_is_echoed_when_supplied(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/plans", headers={CORRELATION_HEADER: "client-corr-42"})
    assert response.headers[CORRELATION_HEADER] == "client-corr-42"


async def test_correlation_id_is_generated_when_absent(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/plans")
    generated = response.headers.get(CORRELATION_HEADER)
    assert generated
    assert generated != "client-corr-42"


async def test_a_malformed_correlation_id_is_replaced(client: httpx.AsyncClient) -> None:
    malformed = "not a valid id with spaces"
    response = await client.get("/api/plans", headers={CORRELATION_HEADER: malformed})
    assert response.headers[CORRELATION_HEADER] != malformed
    assert response.headers[CORRELATION_HEADER]


async def test_unknown_query_parameter_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/plans", params={"pageSize": "10"})

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "UNKNOWN_QUERY_PARAMETER"
    assert body["error"]["details"][0]["field"] == "pageSize"
    assert body["error"]["correlationId"] == response.headers[CORRELATION_HEADER]
    assert body["error"]["retryable"] is False


async def test_unknown_route_uses_the_error_envelope(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "NOT_FOUND"
    assert set(body["error"]) == {"code", "message", "details", "correlationId", "retryable"}
    assert response.headers[CORRELATION_HEADER] == body["error"]["correlationId"]


async def test_wrong_method_maps_to_method_not_allowed(client: httpx.AsyncClient) -> None:
    response = await client.post("/api/plans", json={})

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


async def test_no_undocumented_endpoints_are_exposed(client: httpx.AsyncClient) -> None:
    """ADR-004: every endpoint lives under /api/ and is documented. No /docs, /redoc, /openapi."""
    for path in ("/docs", "/redoc", "/openapi.json", "/health", "/"):
        response = await client.get(path)
        assert response.status_code == 404, f"{path} should not be exposed"
