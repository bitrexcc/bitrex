"""Market data wire schemas (``docs/API.md`` §7.2, §10)."""

from __future__ import annotations

from uuid import UUID

from bitrex.domain.instruments import ContractType, InstrumentStatus, MarginMode
from bitrex.domain.market import MarketOperationalStatus, PriceSource
from bitrex.presentation.schemas.common import CamelModel, DecimalString, Timestamp


class InstrumentSchema(CamelModel):
    id: UUID
    symbol: str
    base_asset: str
    quote_asset: str
    contract_type: ContractType
    status: InstrumentStatus
    price_tick_size: DecimalString
    quantity_step_size: DecimalString
    min_quantity: DecimalString
    min_notional: DecimalString
    max_leverage: int
    contract_multiplier: DecimalString
    margin_mode_support: list[MarginMode]
    launch_at: Timestamp | None


class MarketPriceSchema(CamelModel):
    instrument_id: UUID
    symbol: str
    last_price: DecimalString | None
    mark_price: DecimalString | None
    price_source: PriceSource
    updated_at: Timestamp
    is_stale: bool


class MarketStatusSchema(CamelModel):
    status: MarketOperationalStatus
    provider: str
    last_update_at: Timestamp | None
    trading_enabled: bool
