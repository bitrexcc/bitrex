"""Ports (dependency inversion). Declared by Application, implemented in Infrastructure.

Catalogue source: ``docs/ARCHITECTURE.md`` section 4.2 and ``backend/AGENTS.md`` section 5.

Contract notes (per section 4.1):

* **Transactional behavior:** writes go through ``IUnitOfWork``. A use case opens one unit of work,
  performs all repository/event-store writes inside it, then commits; any ``DomainError`` rolls
  back.
* **Error semantics:** ports raise ``DomainError`` subclasses only (never framework/driver
  exceptions); missing rows return ``None`` or an empty sequence, never ``None`` disguised as data.
* **Idempotency:** ``ILedgerRepository.append`` and ``IEventStore.append`` rely on the unique
  ``(account_id, idempotency_key)`` / ``deduplication_key`` constraints described in
  ``docs/DATABASE.md`` sections 4.2 and 7.1; a duplicate append is a conflict, not a second row.
* **Failure behavior:** market-data reads may raise ``MarketDataUnavailable`` (503) or
  ``MarketDataTimeout`` (504). They never silently return a stale quote as current.

Three ports are added beyond the catalogue and are documented here as required by section 5 of
``backend/AGENTS.md``: ``IIdGenerator`` (UUIDv7 must not be read from a clock inside Domain),
``IPlanRepository`` (``GET /api/plans``), and ``IAdminActionRepository`` (mandatory admin audit).
Each has a deterministic double and contract tests in ``tests/``.

``IOrderMatchingEngine`` is deliberately **not declared yet**: its fill result requires a fee model
(ADR-009), contract sizing (ADR-023) and margin policy (ADR-011), all DECISION REQUIRED. Declaring
it now would force an invented shape.

Per ``docs/ARCHITECTURE.md`` section 4.3, an adapter that is not implemented does not exist. Until
the persistence/market-data/auth decisions are made, these ports have only deterministic test
doubles; no production adapter pretends to be integrated.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol

from bitrex.application.dto import (
    AdminAction,
    EntitlementDecision,
    FundingRate,
    InstrumentSpec,
    PriceQuote,
    ProviderHealth,
)
from bitrex.domain.entities import FeatureFlag, Order, Plan, Position, User
from bitrex.domain.events import DomainEvent
from bitrex.domain.ledger import LedgerEntry


class IClock(Protocol):
    """All business time. ``now()`` is always timezone-aware UTC; ``occurred_at`` comes from
    here."""

    def now(self) -> datetime: ...

    def unix_ms(self) -> int: ...


class IIdGenerator(Protocol):
    """Producer-generated opaque UUIDv7 strings (``docs/API.md`` section 2.5, ADR-013)."""

    def new_id(self) -> str: ...


class IUnitOfWork(Protocol):
    """One transaction per use case. Writes to repositories/events join this boundary."""

    async def begin(self) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...


class ILedgerRepository(Protocol):
    """Append-only ledger. There is intentionally no ``update`` or ``delete`` method."""

    async def append(self, entries: Sequence[LedgerEntry]) -> None: ...

    async def entries_for_user(self, user_id: str) -> Sequence[LedgerEntry]: ...

    async def entries_for_account(self, account_id: str) -> Sequence[LedgerEntry]: ...


class IEventStore(Protocol):
    """Append-only event log.

    ``recorded_at``/``sequence`` are assigned by the store, not the producer.
    """

    async def append(self, events: Sequence[DomainEvent]) -> None: ...

    async def by_aggregate(
        self, aggregate_type: str, aggregate_id: str
    ) -> Sequence[DomainEvent]: ...

    async def by_correlation(self, correlation_id: str) -> Sequence[DomainEvent]: ...


class IUserRepository(Protocol):
    async def get(self, user_id: str) -> User | None: ...

    async def get_by_email(self, email: str) -> User | None: ...


class IOrderRepository(Protocol):
    async def get(self, order_id: str) -> Order | None: ...

    async def list_for_user(self, user_id: str) -> Sequence[Order]: ...

    async def add(self, order: Order) -> None: ...


class IPositionRepository(Protocol):
    async def get(self, position_id: str) -> Position | None: ...

    async def list_for_user(self, user_id: str) -> Sequence[Position]: ...


class IMarketDataProvider(Protocol):
    """Verbatim signature from ``docs/ARCHITECTURE.md`` section 8.1.

    The provider *source* is ADR-014 (DECISION REQUIRED). Declaring the port does not choose it.
    """

    async def get_price(self, symbol: str) -> PriceQuote: ...

    async def get_prices(self, symbols: Sequence[str]) -> Mapping[str, PriceQuote]: ...

    async def get_instruments(self) -> Sequence[InstrumentSpec]: ...

    async def get_funding_rate(self, symbol: str) -> FundingRate | None: ...

    async def health(self) -> ProviderHealth: ...


class IAuthProvider(Protocol):
    """Password hashing only.

    ``AGENTS.md`` section 7.5 and ``docs/SECURITY.md`` section 4 commit to a memory-hard hash with
    per-user salt. Token issuing/validation are **not** declared: ADR-017 (DECISION REQUIRED) owns
    the session shape, and declaring it here would invent an answer.
    """

    def hash_password(self, password: str) -> str: ...

    def verify_password(self, encoded_hash: str, password: str) -> bool: ...


class IEntitlementService(Protocol):
    """ADR-018: every premium-capable use case calls ``check`` before doing work."""

    async def check(self, user_id: str, feature_key: str) -> EntitlementDecision: ...


class IFeatureFlagRepository(Protocol):
    """ADR-019: DB-backed flags, safe default on lookup failure (never default to allow)."""

    async def get(self, key: str) -> FeatureFlag | None: ...

    async def list(self) -> Sequence[FeatureFlag]: ...

    async def save(self, flag: FeatureFlag, *, expected_version: int) -> None: ...


class IPlanRepository(Protocol):
    async def list_active(self) -> Sequence[Plan]: ...

    async def get_default(self) -> Plan | None: ...


class IAdminActionRepository(Protocol):
    """Append-only audit. Records never contain passwords, tokens, cookies or secret env values."""

    async def append(self, action: AdminAction) -> None: ...
