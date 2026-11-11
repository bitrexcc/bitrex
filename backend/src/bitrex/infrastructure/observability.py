"""Structured JSON logging with secret redaction.

ADR-020 (DECISION REQUIRED) governs metrics/tracing/error aggregation. This module implements only
the **interim commitment** recorded in that ADR and ``AGENTS.md`` section 7.11 / section 6:

* every log line carries ``correlation_id`` and ``user_id`` where applicable;
* passwords, tokens, cookies, ``Authorization`` headers and secret values are redacted;
* no external observability service is added.

``docs/SECURITY.md`` section 7: error payloads must not leak stack traces, SQL, internal paths or
dependency versions. This logger is server-side only and never serializes an exception into a
response body.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

REDACTED = "***REDACTED***"

_SENSITIVE_PARTS = frozenset(
    {
        "authorization",
        "cookie",
        "cookies",
        "password",
        "passwd",
        "pwd",
        "secret",
        "token",
        "api_key",
        "apikey",
        "credential",
        "private_key",
        "refresh",
        "session",
        "connection_string",
        "database_url",
    }
)


def _is_sensitive(key: str) -> bool:
    normalized = key.lower().replace("-", "_")
    return any(part in normalized for part in _SENSITIVE_PARTS)


def redact(value: object) -> object:
    """Recursively replace values under sensitive-looking keys. Never mutates the input."""
    if isinstance(value, Mapping):
        return {
            str(key): (REDACTED if _is_sensitive(str(key)) else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple, set, frozenset)):
        return [redact(item) for item in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        context: dict[str, Any] = getattr(record, "bitrex", {})
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": record.getMessage(),
            "correlationId": context.get("correlation_id"),
            "userId": context.get("user_id"),
            "fields": redact(context.get("fields", {})),
        }
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str = "INFO") -> None:
    """Idempotent root-logger configuration. Called once by the app factory."""
    root = logging.getLogger()
    if any(isinstance(handler.formatter, JsonFormatter) for handler in root.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level)


class StructuredLogger:
    """Binds correlation/user identity to every line for the duration of a request."""

    def __init__(
        self,
        name: str,
        *,
        correlation_id: str,
        user_id: str | None = None,
    ) -> None:
        self._logger = logging.getLogger(name)
        self._context = {"correlation_id": correlation_id, "user_id": user_id}

    def _emit(self, level: int, event: str, fields: Mapping[str, object]) -> None:
        self._logger.log(
            level,
            "%s",
            event,
            extra={"bitrex": {**self._context, "fields": dict(fields)}},
        )

    def info(self, event: str, **fields: object) -> None:
        self._emit(logging.INFO, event, fields)

    def warning(self, event: str, **fields: object) -> None:
        self._emit(logging.WARNING, event, fields)

    def error(self, event: str, **fields: object) -> None:
        self._emit(logging.ERROR, event, fields)
