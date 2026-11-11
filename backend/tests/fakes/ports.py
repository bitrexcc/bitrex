"""Deterministic, in-memory implementations of the application ports.

Each double satisfies the same contract as its production counterpart (see
``tests/unit/test_port_contracts.py``). They are intentionally observable: tests assert on
recorded calls, not only on return values, because ADR-018 requires proving the entitlement call
happens.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from bitrex.application.dto import AdminAction, EntitlementDecision
from bitrex.domain.entities import FeatureFlag, Order, Plan, Position, User
from bitrex.domain.events import DomainEvent
from bitrex.domain.exceptions import Conflict, NotFound, VersionConflict
from bitrex.domain.ledger import LedgerEntry

FIXED_EPOCH = datetime(2026, 10, 30, 2, 8, 45, 123000, tzinfo=UTC)


class FrozenClock:
    """Implements ``IClock``. Advances only when a test says so."""

    def __init__(self, moment: datetime = FIXED_EPOCH) -> None:
        self._moment = moment

    def now(self) -> datetime:
        return self._moment

    def unix_ms(self) -> int:
        return int(self._moment.timestamp() * 1000)

    def advance(self, **delta: float) -> None:
        self._moment = self._moment + timedelta(**delta)


class SequentialIdGenerator:
    """Implements ``IIdGenerator`` deterministically, with real UUIDv7 version/variant bits."""

    def __init__(self, *, unix_ms: int = 1_790_000_000_000) -> None:
        self._unix_ms = unix_ms
        self._counter = 0

    def new_id(self) -> str:
        self._counter += 1
        rand_a = self._counter & 0xFFF
        rand_b = self._counter & ((1 << 62) - 1)
        value = (self._unix_ms << 80) | (7 << 76) | (rand_a << 64) | (2 << 62) | rand_b
        return str(uuid.UUID(int=value))


class InMemoryUserRepository:
    def __init__(self, users: Sequence[User] = ()) -> None:
        self._users = {user.user_id: user for user in users}

    async def get(self, user_id: str) -> User | None:
        return self._users.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        normalized = email.strip().lower()
        return next(
            (user for user in self._users.values() if user.email.lower() == normalized),
            None,
        )

    def add(self, user: User) -> None:
        self._users[user.user_id] = user


class InMemoryLedgerRepository:
    """Append-only in memory. Mirrors the unique ``(account_id, idempotency_key)`` rule."""

    def __init__(self) -> None:
        self.entries: list[LedgerEntry] = []
        self._keys: set[tuple[str, str]] = set()

    async def append(self, entries: Sequence[LedgerEntry]) -> None:
        for entry in entries:
            if entry.idempotency_key is not None:
                key = (entry.account_id, entry.idempotency_key)
                if key in self._keys:
                    raise Conflict("Duplicate ledger entry for this idempotency key.")
                self._keys.add(key)
        self.entries.extend(entries)

    async def entries_for_user(self, user_id: str) -> Sequence[LedgerEntry]:
        # The double stores account ids of the form "<userId>:<kind>" so filtering is meaningful.
        return tuple(entry for entry in self.entries if entry.account_id.startswith(f"{user_id}:"))

    async def entries_for_account(self, account_id: str) -> Sequence[LedgerEntry]:
        return tuple(entry for entry in self.entries if entry.account_id == account_id)


class InMemoryEventStore:
    """Append-only, with deduplication-key uniqueness like ``uq_events_deduplication``."""

    def __init__(self) -> None:
        self.events: list[DomainEvent] = []
        self._keys: set[str] = set()

    async def append(self, events: Sequence[DomainEvent]) -> None:
        for event in events:
            if event.deduplication_key is not None:
                if event.deduplication_key in self._keys:
                    raise Conflict("Duplicate event for this deduplication key.")
                self._keys.add(event.deduplication_key)
        self.events.extend(events)

    async def by_aggregate(self, aggregate_type: str, aggregate_id: str) -> Sequence[DomainEvent]:
        return tuple(
            event
            for event in self.events
            if event.aggregate_type == aggregate_type and event.aggregate_id == aggregate_id
        )

    async def by_correlation(self, correlation_id: str) -> Sequence[DomainEvent]:
        return tuple(event for event in self.events if event.correlation_id == correlation_id)


class InMemoryFeatureFlagRepository:
    def __init__(self, flags: Sequence[FeatureFlag] = ()) -> None:
        self._flags = {flag.key: flag for flag in flags}
        self.saved: list[FeatureFlag] = []

    async def get(self, key: str) -> FeatureFlag | None:
        return self._flags.get(key)

    async def list(self) -> Sequence[FeatureFlag]:
        return tuple(self._flags.values())

    async def save(self, flag: FeatureFlag, *, expected_version: int) -> None:
        current = self._flags.get(flag.key)
        if current is None:
            raise NotFound("Feature flag not found.")
        if current.version != expected_version:
            raise VersionConflict(
                "The feature flag changed since you read it.",
                details=[{"field": "version", "issue": "stale"}],
            )
        self._flags[flag.key] = flag
        self.saved.append(flag)


class InMemoryAdminActionRepository:
    def __init__(self) -> None:
        self.actions: list[AdminAction] = []

    async def append(self, action: AdminAction) -> None:
        self.actions.append(action)


class RecordingUnitOfWork:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def begin(self) -> None:
        self.calls.append("begin")

    async def commit(self) -> None:
        self.calls.append("commit")

    async def rollback(self) -> None:
        self.calls.append("rollback")


class RecordingEntitlementService:
    """Records every call. ADR-018: the call itself is the contract, not just the answer."""

    def __init__(self, *, allow: bool = True, reason: str | None = None) -> None:
        self.calls: list[tuple[str, str]] = []
        self._allow = allow
        self._reason = reason

    async def check(self, user_id: str, feature_key: str) -> EntitlementDecision:
        self.calls.append((user_id, feature_key))
        return EntitlementDecision(
            feature_key=feature_key,
            allowed=self._allow,
            source="plan",
            reason=self._reason,
        )


class InMemoryPlanRepository:
    def __init__(self, plans: Sequence[Plan] = ()) -> None:
        self._plans = tuple(plans)

    async def list_active(self) -> Sequence[Plan]:
        return tuple(plan for plan in self._plans if plan.active)

    async def get_default(self) -> Plan | None:
        return next((plan for plan in self._plans if plan.is_default), None)


class InMemoryOrderRepository:
    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}

    async def get(self, order_id: str) -> Order | None:
        return self._orders.get(order_id)

    async def list_for_user(self, user_id: str) -> Sequence[Order]:
        return tuple(order for order in self._orders.values() if order.user_id == user_id)

    async def add(self, order: Order) -> None:
        if order.order_id in self._orders:
            raise Conflict("Order already exists.")
        self._orders[order.order_id] = order


class InMemoryPositionRepository:
    def __init__(self) -> None:
        self._positions: dict[str, Position] = {}

    async def get(self, position_id: str) -> Position | None:
        return self._positions.get(position_id)

    async def list_for_user(self, user_id: str) -> Sequence[Position]:
        return tuple(
            position for position in self._positions.values() if position.user_id == user_id
        )


__all__ = [
    "FIXED_EPOCH",
    "FrozenClock",
    "InMemoryAdminActionRepository",
    "InMemoryEventStore",
    "InMemoryFeatureFlagRepository",
    "InMemoryLedgerRepository",
    "InMemoryOrderRepository",
    "InMemoryPlanRepository",
    "InMemoryPositionRepository",
    "InMemoryUserRepository",
    "RecordingEntitlementService",
    "RecordingUnitOfWork",
    "SequentialIdGenerator",
]
