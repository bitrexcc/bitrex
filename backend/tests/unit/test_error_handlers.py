"""Error envelope handlers, including the 500 path that never leaks internals."""

from __future__ import annotations

import json

import pytest
from starlette.requests import Request

from bitrex.domain.exceptions import InsufficientMargin, NotFound
from bitrex.presentation.errors import domain_error_handler, unhandled_error_handler


def _request(correlation_id: str | None = "corr-1") -> Request:
    state: dict[str, object] = {}
    if correlation_id is not None:
        state["correlation_id"] = correlation_id
    scope: dict[str, object] = {
        "type": "http",
        "method": "GET",
        "path": "/api/plans",
        "headers": [],
        "query_string": b"",
        "state": state,
    }
    return Request(scope)  # type: ignore[arg-type]


async def test_domain_error_maps_to_the_documented_status_and_code() -> None:
    response = await domain_error_handler(
        _request(),
        InsufficientMargin(
            "Not enough available margin for this order.",
            details=[{"field": "quantity", "issue": "exceeds_available_margin"}],
        ),
    )
    body = json.loads(response.body)

    assert response.status_code == 422
    assert body["error"]["code"] == "INSUFFICIENT_MARGIN"
    assert body["error"]["retryable"] is False
    assert body["error"]["correlationId"] == "corr-1"
    assert body["error"]["details"][0]["field"] == "quantity"


async def test_not_found_maps_to_404() -> None:
    response = await domain_error_handler(_request(), NotFound())
    assert response.status_code == 404
    assert json.loads(response.body)["error"]["code"] == "NOT_FOUND"


async def test_unhandled_error_returns_a_generic_body() -> None:
    response = await unhandled_error_handler(_request(), RuntimeError("secret internal detail"))
    body = json.loads(response.body)
    text = response.body.decode()

    assert response.status_code == 500
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert body["error"]["message"] == "Unexpected server error."
    assert body["error"]["retryable"] is True
    assert body["error"]["details"] == []

    # No stack trace, exception message, SQL, path, or dependency version may reach the client.
    for leak in ("secret internal detail", "Traceback", "RuntimeError", "site-packages", ".py"):
        assert leak not in text


async def test_missing_correlation_id_falls_back_without_crashing() -> None:
    response = await unhandled_error_handler(_request(correlation_id=None), RuntimeError("x"))
    assert json.loads(response.body)["error"]["correlationId"] == "unavailable"


@pytest.mark.parametrize("error", [InsufficientMargin(), NotFound()])
async def test_envelope_keys_are_exactly_the_documented_five(error: Exception) -> None:
    response = await domain_error_handler(_request(), error)
    body = json.loads(response.body)
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details", "correlationId", "retryable"}
