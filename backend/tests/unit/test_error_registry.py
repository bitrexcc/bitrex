"""The error registry must match ``docs/API.md`` section 3.2 exactly.

This is a contract test: a new code added to the docs without code (or vice versa) fails here.
"""

from __future__ import annotations

import pytest

from bitrex.domain.exceptions import (
    ERROR_REGISTRY,
    AccountBlocked,
    DomainError,
    InsufficientMargin,
    NotFound,
    OrderNotCancellable,
    RateLimited,
)

DOCUMENTED: dict[str, int] = {
    "VALIDATION_ERROR": 400,
    "UNKNOWN_QUERY_PARAMETER": 400,
    "INVALID_SORT_FIELD": 400,
    "INVALID_CURSOR": 400,
    "IDEMPOTENCY_KEY_REQUIRED": 400,
    "UNAUTHENTICATED": 401,
    "INVALID_CREDENTIALS": 401,
    "TOKEN_EXPIRED": 401,
    "FORBIDDEN": 403,
    "ACCOUNT_BLOCKED": 403,
    "ENTITLEMENT_REQUIRED": 403,
    "FEATURE_DISABLED": 403,
    "NOT_FOUND": 404,
    "METHOD_NOT_ALLOWED": 405,
    "CONFLICT": 409,
    "VERSION_CONFLICT": 409,
    "IDEMPOTENCY_KEY_REUSED": 409,
    "EMAIL_ALREADY_REGISTERED": 409,
    "ORDER_NOT_CANCELLABLE": 409,
    "POSITION_ALREADY_CLOSED": 409,
    "INSUFFICIENT_MARGIN": 422,
    "INSUFFICIENT_BALANCE": 422,
    "INVALID_QUANTITY": 422,
    "INVALID_PRICE": 422,
    "LEVERAGE_EXCEEDS_LIMIT": 422,
    "MARKET_CLOSED": 422,
    "MARKET_DATA_STALE": 503,
    "RATE_LIMITED": 429,
    "INTERNAL_ERROR": 500,
    "SERVICE_UNAVAILABLE": 503,
    "DEPENDENCY_TIMEOUT": 504,
}


def test_registry_has_no_undocumented_codes() -> None:
    assert set(ERROR_REGISTRY) == set(DOCUMENTED)


@pytest.mark.parametrize(("code", "status"), sorted(DOCUMENTED.items()))
def test_documented_status_codes_match(code: str, status: int) -> None:
    assert ERROR_REGISTRY[code][0] == status


@pytest.mark.parametrize(
    ("error", "status", "retryable"),
    [
        (NotFound(), 404, False),
        (AccountBlocked(), 403, False),
        (InsufficientMargin(), 422, False),
        (OrderNotCancellable(), 409, False),
        (RateLimited(), 429, True),
    ],
)
def test_error_objects_expose_status_and_retryability(
    error: DomainError, status: int, retryable: bool
) -> None:
    assert error.status == status
    assert error.retryable is retryable
    assert error.code in ERROR_REGISTRY
    assert error.message


def test_unknown_code_cannot_be_constructed_silently() -> None:
    class BogusError(DomainError):
        code = "TOTALLY_NEW_CODE"

    with pytest.raises(KeyError):
        _ = BogusError().status


def test_details_are_preserved_for_the_envelope() -> None:
    error = InsufficientMargin(
        "Not enough available margin for this order.",
        details=[{"field": "quantity", "issue": "exceeds_available_margin"}],
    )
    assert error.details == [{"field": "quantity", "issue": "exceeds_available_margin"}]
