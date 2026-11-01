"""Typed command objects. Presentation validates the wire shape, then builds these."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from bitrex.domain.instruments import MarginMode
from bitrex.domain.market import TriggerBy
from bitrex.domain.orders import OrderSide, OrderType, PositionSide, TimeInForce


@dataclass(frozen=True, slots=True)
class ProtectiveOrderInput:
    trigger_price: Decimal
    trigger_by: TriggerBy | None = None
    price: Decimal | None = None
    quantity: Decimal | None = None


@dataclass(frozen=True, slots=True)
class PlaceOrderCommand:
    user_id: UUID
    client_order_id: str
    instrument_id: UUID
    order_type: OrderType
    side: OrderSide
    quantity: Decimal
    price: Decimal | None = None
    trigger_price: Decimal | None = None
    trigger_by: TriggerBy | None = None
    reduce_only: bool = False
    time_in_force: TimeInForce = TimeInForce.GTC
    leverage: int | None = None
    margin_mode: MarginMode | None = None
    position_side: PositionSide | None = None
    take_profit: ProtectiveOrderInput | None = None
    stop_loss: ProtectiveOrderInput | None = None
    correlation_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class ClosePositionCommand:
    user_id: UUID
    position_id: UUID
    reason: str | None = None
    correlation_id: UUID | None = None
