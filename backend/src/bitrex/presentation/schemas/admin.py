"""Administration wire schemas (``docs/API.md`` §7.6, §14)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from bitrex.domain.identity import UserStatus
from bitrex.domain.operations import AdminOutcome, ErrorSeverity
from bitrex.presentation.schemas.account import BalanceSchema
from bitrex.presentation.schemas.common import CamelModel, DecimalString, Timestamp
from bitrex.presentation.schemas.trading import FillSchema, OrderSchema, PositionSchema
from bitrex.presentation.schemas.user import UserSchema


class AdminUserSummarySchema(UserSchema):
    balance: BalanceSchema | None
    open_position_count: int
    open_order_count: int
    last_activity_at: Timestamp | None
    blocked_at: Timestamp | None
    blocked_reason: str | None


class AdminUserDetailSchema(AdminUserSummarySchema):
    positions: list[PositionSchema]
    recent_orders: list[OrderSchema]


class AdminOrderSchema(OrderSchema):
    user_id: UUID
    user_email: str


class AdminPositionSchema(PositionSchema):
    user_id: UUID
    user_status: UserStatus


class AdminFillSchema(FillSchema):
    user_id: UUID
    user_email: str


class AdminEventSchema(CamelModel):
    event_id: UUID
    event_type: str
    schema_version: int
    aggregate_type: str
    aggregate_id: str
    aggregate_version: int
    sequence: int
    user_id: UUID | None
    occurred_at: Timestamp
    recorded_at: Timestamp
    correlation_id: str | None
    causation_id: str | None
    payload: dict[str, Any]


class TradeStatsWindowSchema(CamelModel):
    from_: Timestamp
    to: Timestamp


class TradeStatsSchema(CamelModel):
    window: TradeStatsWindowSchema
    total_volume: DecimalString
    total_fills: int
    total_fees: DecimalString
    active_users: int
    open_positions: int
    open_order_count: int


class AdminActionSchema(CamelModel):
    id: UUID
    actor_user_id: UUID
    actor_email: str
    action: str
    target_type: str
    target_id: str | None
    outcome: AdminOutcome
    reason: str | None
    correlation_id: str | None
    metadata: dict[str, Any]
    occurred_at: Timestamp
    recorded_at: Timestamp


class AdminErrorSchema(CamelModel):
    id: UUID
    severity: ErrorSeverity
    message: str
    error_code: str | None
    request_id: str | None
    correlation_id: str | None
    user_id: str | None
    occurred_at: Timestamp
    metadata: dict[str, Any]


class AdminFeatureFlagSchema(CamelModel):
    key: str
    description: str
    enabled: bool
    default_enabled: bool
    updated_at: Timestamp
    updated_by: str | None


class BlockUserRequestSchema(CamelModel):
    reason: str


class UpdateFeatureFlagRequestSchema(CamelModel):
    enabled: bool
    reason: str


class SystemStatusDatabaseSchema(CamelModel):
    status: str
    latency_ms: int


class SystemStatusMarketDataSchema(CamelModel):
    status: str
    provider: str
    last_update_at: Timestamp | None
    staleness_seconds: int


class SystemStatusSchema(CamelModel):
    database: SystemStatusDatabaseSchema
    market_data: SystemStatusMarketDataSchema
    trading_enabled: bool
    app_version: str
    server_time: Timestamp
    uptime_seconds: int
