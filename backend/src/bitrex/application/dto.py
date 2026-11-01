"""Application-level view models.

These are the shapes use cases return to presentation. They contain no transport concerns (no HTTP
status, no Pydantic) and no provider-specific data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from bitrex.domain.accounts import Account
from bitrex.domain.fills import Fill
from bitrex.domain.identity import User
from bitrex.domain.market import PriceSource
from bitrex.domain.orders import Order
from bitrex.domain.positions import Position


@dataclass(frozen=True, slots=True)
class BalanceSnapshot:
    settlement_asset: str
    collateral_balance: Decimal
    reserved_margin: Decimal
    unrealized_pnl: Decimal
    equity: Decimal
    free_margin: Decimal
    realized_pnl_total: Decimal
    as_of: datetime
    price_source: PriceSource


@dataclass(frozen=True, slots=True)
class AuthenticatedSession:
    user: User
    access_token: str
    expires_in: int
    refresh_token: str | None


@dataclass(frozen=True, slots=True)
class AccountOverview:
    account: Account
    balance: BalanceSnapshot


@dataclass(frozen=True, slots=True)
class ExecutionResult:
    order: Order
    position: Position | None
    fill: Fill | None


@dataclass(frozen=True, slots=True)
class ClosePositionResult:
    order: Order
    position: Position
    fill: Fill | None


@dataclass(frozen=True, slots=True)
class AdminUserSummary:
    user: User
    balance: BalanceSnapshot | None
    open_position_count: int
    open_order_count: int


@dataclass(frozen=True, slots=True)
class AdminUserDetail:
    summary: AdminUserSummary
    positions: list[PricedPosition]
    recent_orders: list[Order]


@dataclass(frozen=True, slots=True)
class TradeStats:
    window_from: datetime
    window_to: datetime
    total_volume: Decimal
    total_fills: int
    total_fees: Decimal
    active_users: int
    open_positions: int
    open_orders: int


@dataclass(frozen=True, slots=True)
class AdminOrderRow:
    order: Order
    user_email: str


@dataclass(frozen=True, slots=True)
class AdminFillRow:
    fill: Fill
    user_email: str


@dataclass(frozen=True, slots=True)
class AdminPositionRow:
    priced: PricedPosition
    user_status: str


@dataclass(frozen=True, slots=True)
class MarketDataHealth:
    status: str
    provider: str
    last_update_at: datetime | None
    staleness_seconds: int


@dataclass(frozen=True, slots=True)
class SystemStatusView:
    database_status: str
    database_latency_ms: int
    market_data: MarketDataHealth
    trading_enabled: bool
    app_version: str
    server_time: datetime
    uptime_seconds: int


@dataclass(frozen=True, slots=True)
class PricedPosition:
    """A position plus the valuation snapshot the API reports alongside it."""

    position: Position
    mark_price: Decimal | None
    unrealized_pnl: Decimal
    notional: Decimal
    maintenance_margin: Decimal
    user_id: UUID | None = None
