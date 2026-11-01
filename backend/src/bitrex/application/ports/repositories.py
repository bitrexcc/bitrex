"""Repository and unit-of-work ports.

Repositories load and persist aggregates; they never commit. The transaction boundary belongs to the
application layer through :class:`IUnitOfWork` (``docs/ARCHITECTURE.md`` §2).

Pagination is cursor/keyset based: ``after`` carries the sort key and id of the last item of the
previous page, already decoded and validated by the application layer.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol, Self
from uuid import UUID

from bitrex.domain.accounts import Account
from bitrex.domain.entitlements import EntitlementDecision  # noqa: F401  (re-exported for adapters)
from bitrex.domain.events import DomainEvent
from bitrex.domain.fills import Fill
from bitrex.domain.identity import RoleCode, User, UserStatus
from bitrex.domain.instruments import Instrument, InstrumentStatus
from bitrex.domain.ledger import (
    AccountOwner,
    AccountType,
    Balances,
    EntryType,
    LedgerEntry,
    LedgerReferenceType,
    PlannedTransaction,
)
from bitrex.domain.operations import (
    AdminAction,
    AdminOutcome,
    ErrorLogEntry,
    ErrorSeverity,
    FeatureFlag,
    IdempotencyRecord,
)
from bitrex.domain.orders import Order, OrderStatus, OrderType
from bitrex.domain.positions import Position, PositionStatus
from bitrex.domain.sessions import RefreshToken, UserSession
from bitrex.domain.subscriptions import Plan, Subscription

SortKey = tuple[datetime, UUID]


@dataclass(frozen=True, slots=True)
class UserFilter:
    q: str | None = None
    statuses: tuple[UserStatus, ...] = ()
    has_open_positions: bool | None = None
    registered_from: datetime | None = None
    registered_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class OrderFilter:
    user_id: UUID | None = None
    statuses: tuple[OrderStatus, ...] = ()
    instrument_id: UUID | None = None
    types: tuple[OrderType, ...] = ()
    client_order_id: str | None = None
    created_from: datetime | None = None
    created_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class PositionFilter:
    user_id: UUID | None = None
    statuses: tuple[PositionStatus, ...] = ()
    instrument_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class FillFilter:
    user_id: UUID | None = None
    instrument_id: UUID | None = None
    order_id: UUID | None = None
    position_id: UUID | None = None
    executed_from: datetime | None = None
    executed_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class LedgerFilter:
    user_id: UUID
    entry_types: tuple[EntryType, ...] = ()
    reference_type: LedgerReferenceType | None = None
    posted_from: datetime | None = None
    posted_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class EventFilter:
    event_types: tuple[str, ...] = ()
    user_id: UUID | None = None
    aggregate_type: str | None = None
    aggregate_id: UUID | None = None
    correlation_id: UUID | None = None
    event_id: UUID | None = None
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class ErrorFilter:
    severities: tuple[ErrorSeverity, ...] = ()
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None
    request_id: str | None = None
    correlation_id: str | None = None


@dataclass(frozen=True, slots=True)
class AdminActionFilter:
    actor_user_id: UUID | None = None
    target_type: str | None = None
    target_id: UUID | None = None
    actions: tuple[str, ...] = ()
    outcomes: tuple[AdminOutcome, ...] = ()
    correlation_id: UUID | None = None
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class TradeStatsAggregate:
    total_volume: Decimal
    total_fills: int
    total_fees: Decimal
    active_users: int


@dataclass(frozen=True, slots=True)
class NewSession:
    id: UUID
    user_id: UUID
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    user_agent: str | None
    ip_hash: str | None


@dataclass(frozen=True, slots=True)
class NewRefreshToken:
    id: UUID
    session_id: UUID
    token_hash: str
    issued_at: datetime
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class OrderCounts:
    open_orders: int = 0
    open_positions: int = 0


@dataclass(slots=True)
class RepositoryBundle:
    """Convenience holder so adapters can expose the same accessors the UoW protocol declares."""

    users: IUserRepository
    sessions: ISessionRepository
    accounts: IAccountRepository
    ledger: ILedgerRepository
    instruments: IInstrumentRepository
    orders: IOrderRepository
    positions: IPositionRepository
    fills: IFillRepository
    events: IEventStore
    plans: IPlanRepository
    flags: IFeatureFlagRepository
    admin_actions: IAdminActionRepository
    error_logs: IErrorLogRepository
    idempotency: IIdempotencyRepository


class IUserRepository(Protocol):
    def add(self, user: User) -> None: ...

    def get(self, user_id: UUID) -> User | None: ...

    def get_by_email(self, email: str) -> User | None: ...

    def get_many(self, user_ids: Sequence[UUID]) -> dict[UUID, User]: ...

    def save(self, user: User) -> None: ...

    def list_users(
        self, filters: UserFilter, *, after: SortKey | None, limit: int
    ) -> list[User]: ...

    def list_roles(self, user_ids: Sequence[UUID]) -> dict[UUID, tuple[RoleCode, ...]]: ...

    def grant_role(self, user_id: UUID, role: RoleCode, *, granted_by: UUID | None) -> None: ...


class ISessionRepository(Protocol):
    def add_session(self, session: NewSession) -> None: ...

    def get_session(self, session_id: UUID) -> UserSession | None: ...

    def touch_session(self, session_id: UUID, now: datetime) -> None: ...

    def revoke_session(self, session_id: UUID, now: datetime) -> None: ...

    def revoke_all_for_user(self, user_id: UUID, now: datetime) -> None: ...

    def add_refresh_token(self, token: NewRefreshToken) -> None: ...

    def get_refresh_token(self, token_hash: str) -> RefreshToken | None: ...

    def mark_refresh_used(
        self, token_id: UUID, now: datetime, replaced_by_id: UUID | None
    ) -> None: ...

    def revoke_refresh_token(self, token_id: UUID, now: datetime) -> None: ...

    def revoke_session_refresh_tokens(self, session_id: UUID, now: datetime) -> None: ...


class IAccountRepository(Protocol):
    def add(self, account: Account) -> None: ...

    def get_for_user(self, user_id: UUID) -> Account | None: ...


class ILedgerRepository(Protocol):
    def ensure_account(
        self,
        *,
        owner: AccountOwner,
        account_type: AccountType,
        asset: str,
        user_id: UUID | None = None,
    ) -> UUID: ...

    def user_account_ids(self, user_id: UUID) -> dict[AccountType, UUID]: ...

    def append(self, transaction: PlannedTransaction) -> UUID: ...

    def balances(self, user_id: UUID, asset: str) -> Balances: ...

    def totals(self, user_id: UUID, account_type: AccountType) -> Decimal: ...

    def list_entries(
        self, filters: LedgerFilter, *, after: SortKey | None, limit: int
    ) -> list[LedgerEntry]: ...


class IInstrumentRepository(Protocol):
    def add(self, instrument: Instrument) -> None: ...

    def get(self, instrument_id: UUID) -> Instrument | None: ...

    def get_by_symbol(self, symbol: str) -> Instrument | None: ...

    def list_instruments(
        self,
        *,
        statuses: tuple[InstrumentStatus, ...],
        q: str | None,
        after: tuple[str, UUID] | None,
        limit: int,
    ) -> list[Instrument]: ...

    def list_tradable(self) -> list[Instrument]: ...


class IOrderRepository(Protocol):
    def add(self, order: Order) -> None: ...

    def get(self, order_id: UUID) -> Order | None: ...

    def save(self, order: Order) -> None: ...

    def get_by_client_order_id(self, user_id: UUID, client_order_id: str) -> Order | None: ...

    def list_orders(
        self, filters: OrderFilter, *, after: SortKey | None, limit: int
    ) -> list[Order]: ...

    def list_working(self, *, instrument_id: UUID | None = None) -> list[Order]: ...

    def list_for_position(self, position_id: UUID) -> list[Order]: ...

    def list_children(self, parent_order_ids: Sequence[UUID]) -> list[Order]: ...

    def count_working(self, *, user_id: UUID | None = None) -> int: ...


class IPositionRepository(Protocol):
    def add(self, position: Position) -> None: ...

    def get(self, position_id: UUID) -> Position | None: ...

    def save(self, position: Position) -> None: ...

    def find_open(self, user_id: UUID, instrument_id: UUID) -> Position | None: ...

    def list_positions(
        self, filters: PositionFilter, *, after: SortKey | None, limit: int
    ) -> list[Position]: ...

    def list_open(self) -> list[Position]: ...

    def list_open_for_user(self, user_id: UUID, limit: int = 50) -> list[Position]: ...

    def count_open(self, *, user_id: UUID | None = None) -> int: ...


class IFillRepository(Protocol):
    def add(self, fill: Fill) -> None: ...

    def list_fills(
        self, filters: FillFilter, *, after: SortKey | None, limit: int
    ) -> list[Fill]: ...

    def aggregate_stats(
        self,
        *,
        executed_from: datetime,
        executed_to: datetime,
        instrument_id: UUID | None = None,
    ) -> TradeStatsAggregate: ...


class IEventStore(Protocol):
    def append(self, event: DomainEvent) -> DomainEvent: ...

    def list_events(
        self, filters: EventFilter, *, after_sequence: int | None, limit: int
    ) -> list[DomainEvent]: ...


class IPlanRepository(Protocol):
    def list_plans(self) -> list[Plan]: ...

    def get_plan(self, plan_id: UUID) -> Plan | None: ...

    def get_default_plan(self) -> Plan | None: ...

    def feature_keys_for_plan(self, plan_id: UUID) -> set[str]: ...

    def get_active_subscription(self, user_id: UUID) -> Subscription | None: ...

    def create_subscription(
        self,
        *,
        subscription_id: UUID,
        user_id: UUID,
        plan_id: UUID,
        now: datetime,
        status: str,
    ) -> Subscription: ...


class IFeatureFlagRepository(Protocol):
    def list_flags(self) -> list[FeatureFlag]: ...

    def get(self, key: str) -> FeatureFlag | None: ...

    def update(
        self, key: str, *, enabled: bool, updated_by: UUID | None, now: datetime
    ) -> FeatureFlag | None: ...


class IAdminActionRepository(Protocol):
    def add(self, action: AdminAction) -> None: ...

    def list_actions(
        self, filters: AdminActionFilter, *, after: SortKey | None, limit: int
    ) -> list[AdminAction]: ...


class IErrorLogRepository(Protocol):
    def add(self, entry: ErrorLogEntry) -> None: ...

    def list_errors(
        self, filters: ErrorFilter, *, after: SortKey | None, limit: int
    ) -> list[ErrorLogEntry]: ...


class IIdempotencyRepository(Protocol):
    def get(self, *, user_id: UUID, route: str, key: str) -> IdempotencyRecord | None: ...

    def add(self, record: IdempotencyRecord) -> None: ...

    def purge_expired(self, now: datetime) -> int: ...


class IUnitOfWork(Protocol):
    """Transaction scope plus repository accessors. ``commit`` is the only way to persist."""

    users: IUserRepository
    sessions: ISessionRepository
    accounts: IAccountRepository
    ledger: ILedgerRepository
    instruments: IInstrumentRepository
    orders: IOrderRepository
    positions: IPositionRepository
    fills: IFillRepository
    events: IEventStore
    plans: IPlanRepository
    flags: IFeatureFlagRepository
    admin_actions: IAdminActionRepository
    error_logs: IErrorLogRepository
    idempotency: IIdempotencyRepository

    def __enter__(self) -> Self: ...

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None: ...

    def commit(self) -> None: ...

    def rollback(self) -> None: ...
