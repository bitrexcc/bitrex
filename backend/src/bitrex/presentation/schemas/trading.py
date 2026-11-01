"""Trading wire schemas (``docs/API.md`` §7.4, §12).

Request monetary fields are **strings** on purpose: they are parsed into ``Decimal`` by the application
layer, so a JSON float can never be silently accepted and rounded.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from bitrex.domain.fills import LiquidityRole
from bitrex.domain.instruments import MarginMode
from bitrex.domain.market import TriggerBy
from bitrex.domain.orders import (
    OrderSide,
    OrderStatus,
    OrderType,
    PositionSide,
    TimeInForce,
)
from bitrex.domain.positions import PositionSide as PositionDirection
from bitrex.domain.positions import PositionStatus
from bitrex.presentation.schemas.common import (
    CamelModel,
    CamelRequest,
    DecimalString,
    Timestamp,
)


class ProtectiveOrderConfigSchema(CamelModel):
    trigger_price: DecimalString
    trigger_by: TriggerBy
    price: DecimalString | None
    quantity: DecimalString | None
    is_active: bool
    resulting_order_id: UUID | None


class OrderSchema(CamelModel):
    id: UUID
    client_order_id: str | None
    instrument_id: UUID
    symbol: str
    type: OrderType
    side: OrderSide
    position_side: PositionSide
    status: OrderStatus
    price: DecimalString | None
    trigger_price: DecimalString | None
    trigger_by: TriggerBy | None
    quantity: DecimalString
    filled_quantity: DecimalString
    average_fill_price: DecimalString | None
    reduce_only: bool
    time_in_force: TimeInForce
    leverage: int | None
    margin_mode: MarginMode | None
    take_profit: ProtectiveOrderConfigSchema | None
    stop_loss: ProtectiveOrderConfigSchema | None
    rejection_reason: str | None
    created_at: Timestamp
    updated_at: Timestamp
    canceled_at: Timestamp | None
    filled_at: Timestamp | None
    version: int


class FillSchema(CamelModel):
    id: UUID
    order_id: UUID
    position_id: UUID | None
    instrument_id: UUID
    symbol: str
    side: OrderSide
    price: DecimalString
    quantity: DecimalString
    notional: DecimalString
    fee: DecimalString
    fee_asset: str
    fee_rate: DecimalString
    liquidity_role: LiquidityRole
    realized_pnl: DecimalString | None
    executed_at: Timestamp


class PositionSchema(CamelModel):
    id: UUID
    instrument_id: UUID
    symbol: str
    side: PositionDirection
    status: PositionStatus
    quantity: DecimalString
    entry_price: DecimalString
    mark_price: DecimalString | None
    notional: DecimalString
    leverage: int
    margin_mode: MarginMode
    isolated_margin: DecimalString | None
    liquidation_price: DecimalString | None
    unrealized_pnl: DecimalString
    realized_pnl: DecimalString
    maintenance_margin: DecimalString
    opened_at: Timestamp
    updated_at: Timestamp
    closed_at: Timestamp | None
    version: int


class ClosePositionResultSchema(CamelModel):
    order: OrderSchema
    position: PositionSchema
    fill: FillSchema | None


class ProtectiveOrderInputSchema(CamelRequest):
    trigger_price: str
    trigger_by: TriggerBy | None = None
    price: str | None = None
    quantity: str | None = None


class CreateOrderRequestSchema(CamelRequest):
    client_order_id: str = Field(min_length=1, max_length=36)
    instrument_id: UUID
    type: OrderType
    side: OrderSide
    position_side: PositionSide | None = None
    quantity: str
    price: str | None = None
    trigger_price: str | None = None
    trigger_by: TriggerBy | None = None
    reduce_only: bool = False
    time_in_force: TimeInForce = TimeInForce.GTC
    leverage: int | None = None
    margin_mode: MarginMode | None = None
    take_profit: ProtectiveOrderInputSchema | None = None
    stop_loss: ProtectiveOrderInputSchema | None = None


class ClosePositionRequestSchema(CamelRequest):
    reason: str | None = Field(default=None, max_length=140)
