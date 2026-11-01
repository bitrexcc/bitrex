"""Deterministic simulated market data provider.

Prices come from configuration plus an optional scenario function; there is no randomness, so a test,
a replay and a local demo see identical quotes for identical inputs. The provider is **test/demo data**
and is labelled as such in ``GET /api/market/status`` through its provider name.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal

from bitrex.application.ports.clock import IClock
from bitrex.domain.instruments import Instrument
from bitrex.domain.market import (
    MarketOperationalStatus,
    MarketSnapshot,
    PriceSource,
    Quote,
)
from bitrex.domain.money import quantize_price
from bitrex.infrastructure.market_data.scenarios import (
    ScenarioPriceFunction,
    static_scenario,
)

_MARK_OFFSET_DENOMINATOR = Decimal(10000)


class SimulatedMarketDataProvider:
    def __init__(
        self,
        *,
        prices: dict[str, Decimal],
        clock: IClock,
        mark_offsets: dict[str, Decimal] | None = None,
        scenario: ScenarioPriceFunction | None = None,
    ) -> None:
        self._prices = prices
        self._clock = clock
        self._mark_offsets = mark_offsets or {}
        self._scenario = scenario or static_scenario()
        self._last_update: datetime | None = None

    @property
    def name(self) -> str:
        return "simulation"

    def snapshot(self, instruments: Sequence[Instrument]) -> MarketSnapshot:
        now = self._clock.now()
        quotes: list[Quote] = []

        for instrument in instruments:
            base = self._prices.get(instrument.symbol)
            if base is None:
                quotes.append(
                    Quote(
                        instrument_id=instrument.id,
                        symbol=instrument.symbol,
                        last_price=None,
                        mark_price=None,
                        price_source=PriceSource.NONE,
                        updated_at=now,
                        is_stale=True,
                    )
                )
                continue

            simulated = self._scenario(instrument.symbol, base, now)
            last_price = quantize_price(simulated, instrument.price_tick_size)
            offset_bps = self._mark_offsets.get(instrument.symbol, Decimal(0))
            mark_price = quantize_price(
                simulated * (Decimal(1) + offset_bps / _MARK_OFFSET_DENOMINATOR),
                instrument.price_tick_size,
            )
            quotes.append(
                Quote(
                    instrument_id=instrument.id,
                    symbol=instrument.symbol,
                    last_price=last_price,
                    mark_price=mark_price,
                    price_source=PriceSource.MARK,
                    updated_at=now,
                    is_stale=False,
                )
            )

        self._last_update = now
        status = (
            MarketOperationalStatus.OPERATIONAL
            if any(quote.price_source is not PriceSource.NONE for quote in quotes)
            else MarketOperationalStatus.UNAVAILABLE
        )
        return MarketSnapshot(quotes=tuple(quotes), provider=self.name, status=status, taken_at=now)

    def status(self) -> MarketOperationalStatus:
        if self._last_update is None:
            return MarketOperationalStatus.OPERATIONAL
        return MarketOperationalStatus.OPERATIONAL

    def last_update_at(self) -> datetime | None:
        return self._last_update
