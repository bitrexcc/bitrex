"""Application-level data transfer objects.

Shapes mirror ``docs/API.md`` field names (converted to snake_case internally) and the port
signatures in ``docs/ARCHITECTURE.md`` sections 4.2 and 8.1. No DTO here introduces a field that
is not in the contract.

Fields whose *values* are gated by an unresolved ADR (maker/taker fee rates, maintenance margin
rate, funding rate) are optional and are ``None`` until those ADRs are approved. Declaring the
field is not choosing its value.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from bitrex.domain.entities import FeatureFlag, Plan
from bitrex.domain.value_objects import InstrumentStatus


@dataclass(frozen=True, slots=True)
class PriceQuote:
    """``docs/API.md`` section 6.1 / ARCHITECTURE.md section 8.1.

    ``last`` and ``mark`` are separate. Which one drives PnL and liquidation is ADR-006
    (DECISION REQUIRED); this DTO does not choose.
    """

    symbol: str
    last: Decimal
    mark: Decimal
    index: Decimal
    bid: Decimal
    ask: Decimal
    change_24h_percent: Decimal
    high_24h: Decimal
    low_24h: Decimal
    volume_24h: Decimal
    source_timestamp: datetime
    received_at: datetime


@dataclass(frozen=True, slots=True)
class InstrumentSpec:
    """``docs/API.md`` section 6.2. Rate fields are placeholders pending ADR-009/011."""

    symbol: str
    base_asset: str
    quote_asset: str
    contract_type: str
    status: InstrumentStatus
    price_scale: int
    quantity_scale: int
    tick_size: Decimal
    step_size: Decimal
    min_quantity: Decimal
    min_notional: Decimal
    max_leverage: int | None = None
    maker_fee_rate: Decimal | None = None
    taker_fee_rate: Decimal | None = None
    maintenance_margin_rate: Decimal | None = None


@dataclass(frozen=True, slots=True)
class FundingRate:
    """Only the fact that a rate exists is documented; interval and formula are ADR-010."""

    symbol: str
    rate: Decimal
    observed_at: datetime


@dataclass(frozen=True, slots=True)
class ProviderHealth:
    """``docs/API.md`` section 6.3. A degraded provider is data, not an error."""

    provider: str
    connected: bool
    last_update_at: datetime | None
    staleness_threshold_seconds: int
    instruments_trading: int
    instruments_halted: int
    degraded: bool


@dataclass(frozen=True, slots=True)
class EntitlementDecision:
    """ADR-018: a decision object, so callers never change when the policy changes."""

    feature_key: str
    allowed: bool
    source: str
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class AccountBalanceLine:
    kind: str
    balance: Decimal


@dataclass(frozen=True, slots=True)
class LedgerBalanceView:
    """Ledger-derived balances only.

    ``docs/API.md`` section 7.2 also defines ``equity`` and ``unrealizedPnl``. Those figures require
    a mark-price policy (ADR-006) and a margin policy (ADR-011), so they are deliberately **not**
    computed here. This DTO is a partial, honest result; it must not be serialized as if it were
    the full ``GET /api/account/balance`` response.
    """

    currency: str
    wallet: Decimal
    available: Decimal
    reserved_margin: Decimal
    as_of: datetime
    accounts: tuple[AccountBalanceLine, ...]


@dataclass(frozen=True, slots=True)
class AdminAction:
    """``docs/API.md`` section 10.13. Never contains passwords, tokens or secrets."""

    action_id: str
    actor_id: str
    action: str
    target_type: str
    target_id: str
    outcome: str
    occurred_at: datetime
    correlation_id: str
    reason: str
    actor_email: str | None = None


@dataclass(frozen=True, slots=True)
class FlagChangeResult:
    flag: FeatureFlag
    action: AdminAction
    event_id: str


@dataclass(frozen=True, slots=True)
class PlanView:
    plan: Plan


@dataclass(frozen=True, slots=True)
class OffsetPage[T]:
    """``docs/API.md`` section 2.8."""

    items: Sequence[T]
    page: int
    page_size: int
    total: int
    has_next: bool


@dataclass(frozen=True, slots=True)
class CursorPage[T]:
    """``docs/API.md`` section 2.8."""

    items: Sequence[T]
    next_cursor: str | None
    has_more: bool


@dataclass(frozen=True, slots=True)
class RequestContext:
    """Traceability threaded from the HTTP boundary into use cases and events."""

    correlation_id: str
    actor_id: str
    actor_email: str | None = None
    extras: dict[str, Any] | None = None
