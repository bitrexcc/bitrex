"""Input validation shared by use cases (``docs/API.md`` §1, ``docs/SECURITY.md`` §4).

Presentation validates the wire shape; this module validates business-level input rules that must hold
regardless of transport. Errors are raised as domain errors so the error envelope stays consistent.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from bitrex.domain.errors import ValidationError

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
MAX_DISPLAY_NAME_LENGTH = 64
MAX_CLIENT_ORDER_ID_LENGTH = 36
MIN_SEARCH_LENGTH = 2


def normalize_email(raw: str) -> str:
    email = raw.strip().lower()
    if len(email) > 254 or not _EMAIL.fullmatch(email):
        raise ValidationError("email must be a valid email address.")
    return email


def validate_password(password: str) -> str:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValidationError(
            f"password must be between {MIN_PASSWORD_LENGTH} and {MAX_PASSWORD_LENGTH} characters."
        )
    if _CONTROL.search(password):
        raise ValidationError("password must not contain control characters.")
    return password


def normalize_display_name(raw: str) -> str:
    name = raw.strip()
    if not 1 <= len(name) <= MAX_DISPLAY_NAME_LENGTH:
        raise ValidationError(
            f"displayName must be between 1 and {MAX_DISPLAY_NAME_LENGTH} characters."
        )
    if _CONTROL.search(name):
        raise ValidationError("displayName must not contain control characters.")
    return name


def validate_client_order_id(raw: str) -> str:
    value = raw.strip()
    if not 1 <= len(value) <= MAX_CLIENT_ORDER_ID_LENGTH:
        raise ValidationError(
            f"clientOrderId must be between 1 and {MAX_CLIENT_ORDER_ID_LENGTH} characters."
        )
    if not value.isascii() or _CONTROL.search(value):
        raise ValidationError("clientOrderId must be printable ASCII.")
    return value


def validate_search_text(q: str | None) -> str | None:
    if q is None:
        return None
    text = q.strip()
    if not text:
        return None
    if len(text) < MIN_SEARCH_LENGTH:
        raise ValidationError(
            f"q must be at least {MIN_SEARCH_LENGTH} characters.",
        )
    return text


def validate_reason(raw: str, *, minimum: int = 4, maximum: int = 500) -> str:
    reason = raw.strip()
    if not minimum <= len(reason) <= maximum:
        raise ValidationError(f"reason must be between {minimum} and {maximum} characters.")
    return reason


def validate_window(
    start: datetime | None,
    end: datetime | None,
    *,
    max_days: int,
    default_days: int | None = None,
    now: datetime | None = None,
) -> tuple[datetime, datetime]:
    """Validate a bounded ``from``/``to`` window and apply the documented defaults."""

    current = now or datetime.now(UTC)
    window_end = end or current
    window_start = start or (window_end - timedelta(days=default_days or max_days))

    if window_start >= window_end:
        raise ValidationError("`from` must be earlier than `to`.")
    if window_end - window_start > timedelta(days=max_days):
        raise ValidationError(f"The time window may not exceed {max_days} days.")
    return window_start, window_end
