"""Normalised market-data vocabulary.

Providers supply their own payloads; adapters translate them into these types at the boundary so no
vendor vocabulary (or SDK) reaches the domain or application layer (``docs/ARCHITECTURE.md`` §8).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


class PriceSource(StrEnum):
    MARK = "MARK"
    LAST = "LAST"
    NONE = "NONE"


class MarketOperationalStatus(StrEnum):
    OPERATIONAL = "OPERATIONAL"
    DEGRADED = "DEGRADED"
    UNAVAILABLE = "UNAVAILABLE"


class TriggerBy(StrEnum):
    MARK_PRICE = "MARK_PRICE"
    LAST_PRICE = "LAST_PRICE"


@dataclass(frozen=True, slots=True)
class Quote:
    instrument_id: UUID
    symbol: str
    last_price: Decimal | None
    mark_price: Decimal | None
    price_source: PriceSource
    updated_at: datetime
    is_stale: bool

    @property
    def reference_price(self) -> Decimal | None:
        """The single price used for valuation and trigger evaluation (ADR-0011)."""

        if self.price_source is PriceSource.MARK:
            return self.mark_price
        if self.price_source is PriceSource.LAST:
            return self.last_price
        return None


@dataclass(frozen=True, slots=True)
class MarketSnapshot:
    quotes: tuple[Quote, ...]
    provider: str
    status: MarketOperationalStatus
    taken_at: datetime

    def by_instrument(self) -> dict[UUID, Quote]:
        return {quote.instrument_id: quote for quote in self.quotes}


@dataclass(frozen=True, slots=True)
class MarketStatusInfo:
    status: MarketOperationalStatus
    provider: str
    last_update_at: datetime | None
    trading_enabled: bool
