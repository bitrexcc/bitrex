"""Domain and application error types.

The ``code`` of every error is a member of the registry in ``docs/API.md`` section 3.2.
This module is pure Python: Presentation maps these to the HTTP error envelope, but it
must never invent a new code here without a contract change.
"""

from __future__ import annotations

from typing import Any, ClassVar

ErrorDetail = dict[str, Any]

#: code -> (HTTP status, retryable). Mirrors docs/API.md section 3.2 exactly.
ERROR_REGISTRY: dict[str, tuple[int, bool]] = {
    "VALIDATION_ERROR": (400, False),
    "UNKNOWN_QUERY_PARAMETER": (400, False),
    "INVALID_SORT_FIELD": (400, False),
    "INVALID_CURSOR": (400, False),
    "IDEMPOTENCY_KEY_REQUIRED": (400, False),
    "UNAUTHENTICATED": (401, False),
    "INVALID_CREDENTIALS": (401, False),
    "TOKEN_EXPIRED": (401, True),
    "FORBIDDEN": (403, False),
    "ACCOUNT_BLOCKED": (403, False),
    "ENTITLEMENT_REQUIRED": (403, False),
    "FEATURE_DISABLED": (403, False),
    "NOT_FOUND": (404, False),
    "METHOD_NOT_ALLOWED": (405, False),
    "CONFLICT": (409, False),
    "VERSION_CONFLICT": (409, True),
    "IDEMPOTENCY_KEY_REUSED": (409, False),
    "EMAIL_ALREADY_REGISTERED": (409, False),
    "ORDER_NOT_CANCELLABLE": (409, False),
    "POSITION_ALREADY_CLOSED": (409, False),
    "INSUFFICIENT_MARGIN": (422, False),
    "INSUFFICIENT_BALANCE": (422, False),
    "INVALID_QUANTITY": (422, False),
    "INVALID_PRICE": (422, False),
    "LEVERAGE_EXCEEDS_LIMIT": (422, False),
    "MARKET_CLOSED": (422, False),
    "MARKET_DATA_STALE": (503, True),
    "RATE_LIMITED": (429, True),
    "INTERNAL_ERROR": (500, True),
    "SERVICE_UNAVAILABLE": (503, True),
    "DEPENDENCY_TIMEOUT": (504, True),
}


class DomainError(Exception):
    """Base class for every error that can cross the HTTP boundary."""

    code: ClassVar[str] = "INTERNAL_ERROR"
    default_message: ClassVar[str] = "Unexpected server error."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: list[ErrorDetail] | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.details: list[ErrorDetail] = details or []
        super().__init__(self.message)

    @property
    def status(self) -> int:
        return ERROR_REGISTRY[self.code][0]

    @property
    def retryable(self) -> bool:
        return ERROR_REGISTRY[self.code][1]


class ValidationError(DomainError):
    code = "VALIDATION_ERROR"
    default_message = "Request validation failed."


class UnknownQueryParameter(DomainError):
    code = "UNKNOWN_QUERY_PARAMETER"
    default_message = "An undocumented query parameter was supplied."


class InvalidSortField(DomainError):
    code = "INVALID_SORT_FIELD"
    default_message = "Undocumented sort field."


class InvalidCursor(DomainError):
    code = "INVALID_CURSOR"
    default_message = "Invalid or expired pagination cursor."


class IdempotencyKeyRequired(DomainError):
    code = "IDEMPOTENCY_KEY_REQUIRED"
    default_message = "Idempotency-Key header is required."


class Unauthenticated(DomainError):
    code = "UNAUTHENTICATED"
    default_message = "Authentication required."


class InvalidCredentials(DomainError):
    code = "INVALID_CREDENTIALS"
    default_message = "Invalid credentials."


class TokenExpired(DomainError):
    code = "TOKEN_EXPIRED"
    default_message = "Access token expired."


class Forbidden(DomainError):
    code = "FORBIDDEN"
    default_message = "You are not permitted to perform this action."


class AccountBlocked(DomainError):
    code = "ACCOUNT_BLOCKED"
    default_message = "This account is blocked."


class EntitlementRequired(DomainError):
    code = "ENTITLEMENT_REQUIRED"
    default_message = "Your plan does not include this feature."


class FeatureDisabled(DomainError):
    code = "FEATURE_DISABLED"
    default_message = "This feature is currently disabled."


class NotFound(DomainError):
    code = "NOT_FOUND"
    default_message = "Resource not found."


class Conflict(DomainError):
    code = "CONFLICT"
    default_message = "The request conflicts with the current state."


class VersionConflict(DomainError):
    code = "VERSION_CONFLICT"
    default_message = "The resource changed since you read it."


class IdempotencyKeyReused(DomainError):
    code = "IDEMPOTENCY_KEY_REUSED"
    default_message = "Idempotency key was already used with a different request."


class EmailAlreadyRegistered(DomainError):
    code = "EMAIL_ALREADY_REGISTERED"
    default_message = "An account with that email already exists."


class OrderNotCancellable(DomainError):
    code = "ORDER_NOT_CANCELLABLE"
    default_message = "Order is already terminal and cannot be cancelled."


class PositionAlreadyClosed(DomainError):
    code = "POSITION_ALREADY_CLOSED"
    default_message = "Position has no open quantity."


class InsufficientMargin(DomainError):
    code = "INSUFFICIENT_MARGIN"
    default_message = "Not enough available margin for this order."


class InsufficientBalance(DomainError):
    code = "INSUFFICIENT_BALANCE"
    default_message = "Not enough available balance."


class InvalidQuantity(DomainError):
    code = "INVALID_QUANTITY"
    default_message = "Quantity fails precision, step or minimum rules."


class InvalidPrice(DomainError):
    code = "INVALID_PRICE"
    default_message = "Price fails tick or precision rules."


class LeverageExceedsLimit(DomainError):
    code = "LEVERAGE_EXCEEDS_LIMIT"
    default_message = "Leverage exceeds the instrument limit."


class MarketClosed(DomainError):
    code = "MARKET_CLOSED"
    default_message = "Instrument is not tradable."


class MarketDataStale(DomainError):
    code = "MARKET_DATA_STALE"
    default_message = "Cannot price risk off a stale quote."


class MarketDataUnavailable(DomainError):
    code = "SERVICE_UNAVAILABLE"
    default_message = "Market data provider is unavailable."


class MarketDataTimeout(DomainError):
    code = "DEPENDENCY_TIMEOUT"
    default_message = "Market data provider timed out."


class RateLimited(DomainError):
    code = "RATE_LIMITED"
    default_message = "Too many requests."


class InvalidOrderState(DomainError):
    code = "CONFLICT"
    default_message = "Illegal order state transition."


class InvalidPositionState(DomainError):
    code = "CONFLICT"
    default_message = "Illegal position state transition."


class ReplayError(DomainError):
    code = "CONFLICT"
    default_message = "Event stream cannot be replayed with the current rules."
