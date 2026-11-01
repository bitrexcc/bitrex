"""Operational records: admin audit trail, error log, idempotency records, feature flags.

These rows are append-only evidence (``docs/SECURITY.md`` §6). Messages and metadata are redacted
**at write time**; a read-time filter would leave the raw store exposed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID


class AdminOutcome(StrEnum):
    SUCCESS = "SUCCESS"
    FAILURE = "FAILURE"
    DENIED = "DENIED"


class ErrorSeverity(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True, slots=True)
class AdminAction:
    id: UUID
    actor_user_id: UUID | None
    actor_email: str | None
    action: str
    target_type: str
    target_id: UUID | None
    outcome: AdminOutcome
    reason: str | None
    metadata: dict[str, Any]
    correlation_id: UUID | None
    occurred_at: datetime
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class ErrorLogEntry:
    id: UUID
    severity: ErrorSeverity
    message: str
    error_code: str | None
    request_id: str | None
    correlation_id: str | None
    user_id: str | None
    metadata: dict[str, Any]
    occurred_at: datetime
    source: str | None


@dataclass(frozen=True, slots=True)
class IdempotencyRecord:
    id: UUID
    user_id: UUID
    route: str
    key: str
    request_hash: str
    status_code: int
    response_body: dict[str, Any] | None
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class FeatureFlag:
    key: str
    description: str
    enabled: bool
    default_enabled: bool
    updated_at: datetime
    updated_by: UUID | None
