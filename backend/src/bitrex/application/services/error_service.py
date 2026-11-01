"""Error-log recording and redaction (``docs/SECURITY.md`` §6).

Redaction happens **at write time**. Keys on the deny list are dropped, and values that look like
bearer tokens are replaced. Free-text messages are truncated so a stack trace or request body cannot
be smuggled into the log.
"""

from __future__ import annotations

from typing import Any

from bitrex.application.ports.clock import IClock, IIdGenerator
from bitrex.application.ports.repositories import IUnitOfWork
from bitrex.domain.operations import ErrorLogEntry, ErrorSeverity

DENY_KEYS = frozenset(
    {
        "password",
        "passwordhash",
        "password_hash",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "cookie",
        "secret",
        "api_key",
        "apikey",
        "jwt",
        "session",
    }
)

MAX_MESSAGE_LENGTH = 500
MAX_METADATA_KEYS = 20


def redact_mapping(values: dict[str, Any]) -> dict[str, Any]:
    redacted: dict[str, Any] = {}
    for index, (key, value) in enumerate(values.items()):
        if index >= MAX_METADATA_KEYS:
            break
        if key.strip().lower() in DENY_KEYS:
            continue
        if isinstance(value, dict):
            redacted[key] = redact_mapping(value)
        elif isinstance(value, str):
            redacted[key] = redact_text(value)
        elif isinstance(value, (int, float, bool)) or value is None:
            redacted[key] = value
        else:
            redacted[key] = type(value).__name__
    return redacted


def redact_text(value: str) -> str:
    lowered = value.lower()
    if "bearer " in lowered:
        return "[redacted]"
    return value[:MAX_MESSAGE_LENGTH]


class ErrorService:
    def __init__(self, *, uow: IUnitOfWork, clock: IClock, ids: IIdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def record(
        self,
        *,
        severity: ErrorSeverity,
        message: str,
        error_code: str | None = None,
        request_id: str | None = None,
        correlation_id: str | None = None,
        user_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        source: str | None = None,
    ) -> None:
        entry = ErrorLogEntry(
            id=self._ids.new_id(),
            severity=severity,
            message=redact_text(message),
            error_code=error_code,
            request_id=request_id,
            correlation_id=correlation_id,
            user_id=user_id,
            metadata=redact_mapping(metadata or {}),
            occurred_at=self._clock.now(),
            source=source,
        )
        self._uow.error_logs.add(entry)
