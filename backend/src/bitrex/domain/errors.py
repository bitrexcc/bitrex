"""Domain errors.

Each error carries the **stable, machine-readable error code** from ``docs/API.md`` §2.1. Codes are
business vocabulary (clients branch on them), so they live in the domain; mapping a code to an HTTP
status is a presentation concern (``bitrex.presentation.errors``).

No error message may contain a stack trace, SQL, a token, a password, or any other internal detail.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ErrorDetail:
    """A field-level explanation rendered into the API error envelope."""

    field: str | None
    issue: str


class DomainError(Exception):
    """Base class for every error that maps to the documented error registry."""

    code: str = "INTERNAL_ERROR"
    default_message: str = "An unexpected error occurred."

    def __init__(
        self,
        message: str | None = None,
        details: tuple[ErrorDetail, ...] = (),
    ) -> None:
        self.message = message or self.default_message
        self.details = details
        super().__init__(self.message)


# --- request / client errors -----------------------------------------------------------------


class ValidationError(DomainError):
    code = "VALIDATION_ERROR"
    default_message = "The request is invalid."


class InvalidCursor(DomainError):
    code = "INVALID_CURSOR"
    default_message = "The pagination cursor is invalid or expired."


class Unauthenticated(DomainError):
    code = "UNAUTHENTICATED"
    default_message = "Authentication is required."


class InvalidCredentials(DomainError):
    code = "INVALID_CREDENTIALS"
    default_message = "Invalid email or password."


class TokenExpired(DomainError):
    code = "TOKEN_EXPIRED"
    default_message = "The access token has expired."


class InvalidToken(DomainError):
    code = "INVALID_TOKEN"
    default_message = "The token is invalid."


class Forbidden(DomainError):
    code = "FORBIDDEN"
    default_message = "You are not allowed to perform this action."


class AdminRequired(DomainError):
    code = "ADMIN_REQUIRED"
    default_message = "Administrator privileges are required."


class AccountBlocked(DomainError):
    code = "ACCOUNT_BLOCKED"
    default_message = "This account is not permitted to perform this action."


class FeatureNotAvailable(DomainError):
    code = "FEATURE_NOT_AVAILABLE"
    default_message = "This feature is not available on your plan."


class NotFound(DomainError):
    code = "NOT_FOUND"
    default_message = "The requested resource was not found."


class EmailAlreadyRegistered(DomainError):
    code = "EMAIL_ALREADY_REGISTERED"
    default_message = "That email address is already registered."


class IdempotencyKeyReused(DomainError):
    code = "IDEMPOTENCY_KEY_REUSED"
    default_message = "This idempotency key was already used with a different request."


class DuplicateClientOrderId(DomainError):
    code = "DUPLICATE_CLIENT_ORDER_ID"
    default_message = "This clientOrderId is already in use."


class OrderNotCancelable(DomainError):
    code = "ORDER_NOT_CANCELABLE"
    default_message = "This order can no longer be canceled."


class PositionNotOpen(DomainError):
    code = "POSITION_NOT_OPEN"
    default_message = "This position is not open."


class MarketClosed(DomainError):
    code = "MARKET_CLOSED"
    default_message = "Trading is currently disabled for this instrument."


class InsufficientMargin(DomainError):
    code = "INSUFFICIENT_MARGIN"
    default_message = "Insufficient free margin for this order."


class InvalidLeverage(DomainError):
    code = "INVALID_LEVERAGE"
    default_message = "The requested leverage is not allowed for this instrument."


class PrecisionViolation(DomainError):
    code = "PRECISION_VIOLATION"
    default_message = "A price or quantity violates the instrument precision."


class BelowMinNotional(DomainError):
    code = "BELOW_MIN_NOTIONAL"
    default_message = "The order notional is below the instrument minimum."


class RiskLimitExceeded(DomainError):
    code = "RISK_LIMIT_EXCEEDED"
    default_message = "The request exceeds a position or notional limit."


class OrderWouldBeInvalid(DomainError):
    code = "ORDER_WOULD_BE_INVALID"
    default_message = "The order would not be valid for the current position."


class RateLimited(DomainError):
    code = "RATE_LIMITED"
    default_message = "Too many requests. Try again later."

    def __init__(self, retry_after_seconds: int, message: str | None = None) -> None:
        self.retry_after_seconds = retry_after_seconds
        super().__init__(message)


class InternalError(DomainError):
    code = "INTERNAL_ERROR"
    default_message = "An unexpected error occurred."


class ServiceUnavailable(DomainError):
    code = "SERVICE_UNAVAILABLE"
    default_message = "A required dependency is unavailable."


class MarketDataUnavailable(DomainError):
    code = "MARKET_DATA_UNAVAILABLE"
    default_message = "Market data is currently unavailable."


class MarketDataStale(DomainError):
    code = "MARKET_DATA_STALE"
    default_message = "Market data is stale; the operation cannot be priced safely."
