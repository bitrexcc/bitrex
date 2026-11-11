"""Domain event envelope (``docs/ARCHITECTURE.md`` section 5.2, AGENTS.md section 5).

Pure module. ``recorded_at`` and ``sequence`` are deliberately **not** part of ``DomainEvent``:
they belong to persistence, are assigned by the database, and are not business facts. The event
store adapter adds them when it maps to a row.

Per ADR-013 (PROPOSED) and ``docs/ARCHITECTURE.md`` section 5.5, an append-only log is a
prerequisite for replay, **not** a guarantee of deterministic replay. Nothing in this module
claims otherwise.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from bitrex.domain.exceptions import ValidationError
from bitrex.domain.value_objects import is_utc

#: Event catalogue from ``docs/ARCHITECTURE.md`` section 5.6. PROPOSED, and reproduced verbatim:
#: no event type outside this set may be emitted without a documented contract change.
EVENT_TYPES: Final[frozenset[str]] = frozenset(
    {
        "user.registered",
        "user.blocked",
        "user.unblocked",
        "session.created",
        "session.revoked",
        "ledger.account_opened",
        "ledger.entry_appended",
        "order.placed",
        "order.accepted",
        "order.rejected",
        "order.partially_filled",
        "order.filled",
        "order.cancelled",
        "order.expired",
        "position.opened",
        "position.increased",
        "position.reduced",
        "position.closed",
        "position.liquidated",
        "funds.reserved",
        "funds.released",
        "fee.charged",
        "funding.applied",
        "feature_flag.changed",
        "admin.action_recorded",
    }
)

AGGREGATE_TYPES: Final[frozenset[str]] = frozenset(
    {"order", "position", "account", "user", "instrument", "feature_flag"}
)


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """A business fact. Immutable; corrections are new events linked by ``causation_id``."""

    event_id: str
    event_type: str
    event_version: int
    aggregate_type: str
    aggregate_id: str
    occurred_at: datetime
    correlation_id: str
    user_id: str | None = None
    causation_id: str | None = None
    deduplication_key: str | None = None
    payload: Mapping[str, object] | None = None

    def __post_init__(self) -> None:
        if not self.event_id:
            raise ValidationError("event_id is required.")
        if self.event_type not in EVENT_TYPES:
            raise ValidationError(
                "Undocumented event type.",
                details=[{"field": "event_type", "issue": "not_in_catalogue"}],
            )
        if self.aggregate_type not in AGGREGATE_TYPES:
            raise ValidationError(
                "Undocumented aggregate type.",
                details=[{"field": "aggregate_type", "issue": "not_in_catalogue"}],
            )
        if self.event_version < 1:
            raise ValidationError("event_version starts at 1.")
        if not self.aggregate_id:
            raise ValidationError("aggregate_id is required.")
        if not self.correlation_id:
            raise ValidationError("correlation_id is required.")
        if not is_utc(self.occurred_at):
            raise ValidationError("occurred_at must be a timezone-aware UTC datetime from IClock.")
        object.__setattr__(self, "payload", dict(self.payload or {}))


def make_event(
    *,
    event_id: str,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    occurred_at: datetime,
    correlation_id: str,
    event_version: int = 1,
    user_id: str | None = None,
    causation_id: str | None = None,
    deduplication_key: str | None = None,
    payload: Mapping[str, object] | None = None,
) -> DomainEvent:
    """Construct an event. All identity and time values come from the caller's ports."""
    return DomainEvent(
        event_id=event_id,
        event_type=event_type,
        event_version=event_version,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        occurred_at=occurred_at,
        correlation_id=correlation_id,
        user_id=user_id,
        causation_id=causation_id,
        deduplication_key=deduplication_key,
        payload=payload,
    )
