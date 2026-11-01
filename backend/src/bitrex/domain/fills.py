"""Executions (fills) — immutable records of what actually traded.

A fill is never edited to reflect a later position change, and never conflated with an order.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from bitrex.domain.orders import OrderSide


class LiquidityRole(StrEnum):
    MAKER = "MAKER"
    TAKER = "TAKER"


@dataclass(slots=True)
class Fill:
    id: UUID
    order_id: UUID
    user_id: UUID
    instrument_id: UUID
    symbol: str
    position_id: UUID | None
    side: OrderSide
    price: Decimal
    quantity: Decimal
    notional: Decimal
    fee: Decimal
    fee_asset: str
    fee_rate: Decimal
    liquidity_role: LiquidityRole
    realized_pnl: Decimal | None
    executed_at: datetime
    ledger_transaction_id: UUID | None = None
