"""Domain event envelope and event type vocabulary.

Events are pure data. They know nothing about JSONB, SQLAlchemy, or the event store; persistence is
behind ``IEventStore``. Money in payloads is always a decimal **string** (``docs/ARCHITECTURE.md``
§5), never a JSON number, so a consumer cannot lose precision.

Append-only is not the same as replayable (ADR-0017). Replay is deterministic only when payloads are
complete, per-aggregate ordering holds, handlers are pure, and external inputs (market data, clock)
were recorded. ``tests/integration/test_event_replay.py`` states exactly which event types are
covered.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID


class AggregateType:
    USER = "USER"
    ACCOUNT = "ACCOUNT"
    ORDER = "ORDER"
    POSITION = "POSITION"
    SUBSCRIPTION = "SUBSCRIPTION"
    FEATURE_FLAG = "FEATURE_FLAG"
    SESSION = "SESSION"


class EventType:
    USER_REGISTERED = "user.registered.v1"
    USER_LOGGED_IN = "user.logged_in.v1"
    USER_LOGOUT = "user.logged_out.v1"
    USER_BLOCKED = "user.blocked.v1"
    USER_UNBLOCKED = "user.unblocked.v1"

    VIRTUAL_BALANCE_CREDITED = "account.virtual_balance_credited.v1"
    MARGIN_RESERVED = "account.margin_reserved.v1"
    MARGIN_RELEASED = "account.margin_released.v1"
    FEE_CHARGED = "account.fee_charged.v1"
    PNL_REALIZED = "account.pnl_realized.v1"
    LIQUIDATION_ADJUSTMENT = "account.liquidation_adjustment.v1"

    ORDER_CREATED = "order.created.v1"
    ORDER_FILLED = "order.filled.v1"
    ORDER_PARTIALLY_FILLED = "order.partially_filled.v1"
    ORDER_CANCELED = "order.canceled.v1"
    ORDER_REJECTED = "order.rejected.v1"
    ORDER_TRIGGERED = "order.triggered.v1"
    ORDER_EXPIRED = "order.expired.v1"

    POSITION_OPENED = "position.opened.v1"
    POSITION_INCREASED = "position.increased.v1"
    POSITION_REDUCED = "position.reduced.v1"
    POSITION_CLOSED = "position.closed.v1"
    TAKE_PROFIT_TRIGGERED = "position.take_profit_triggered.v1"
    STOP_LOSS_TRIGGERED = "position.stop_loss_triggered.v1"
    LIQUIDATION_TRIGGERED = "position.liquidation_triggered.v1"
    POSITION_LIQUIDATED = "position.liquidated.v1"

    SUBSCRIPTION_CREATED = "subscription.created.v1"
    FEATURE_FLAG_CHANGED = "feature_flag.changed.v1"


@dataclass(frozen=True, slots=True)
class DomainEvent:
    """A business transition, ready to be appended in the same transaction as the state change."""

    event_id: UUID
    event_type: str
    schema_version: int
    aggregate_type: str
    aggregate_id: UUID
    aggregate_version: int
    occurred_at: datetime
    correlation_id: UUID | None
    causation_id: str | None
    user_id: UUID | None
    payload: dict[str, Any]
    idempotency_key: str | None = None
    recorded_at: datetime | None = None
    #: Global consumption order assigned by the event store (gap-tolerant; not business order).
    sequence: int = 0

    def with_version(self, aggregate_version: int) -> DomainEvent:
        return DomainEvent(
            event_id=self.event_id,
            event_type=self.event_type,
            schema_version=self.schema_version,
            aggregate_type=self.aggregate_type,
            aggregate_id=self.aggregate_id,
            aggregate_version=aggregate_version,
            occurred_at=self.occurred_at,
            correlation_id=self.correlation_id,
            causation_id=self.causation_id,
            user_id=self.user_id,
            payload=self.payload,
            idempotency_key=self.idempotency_key,
            recorded_at=self.recorded_at,
            sequence=self.sequence,
        )
