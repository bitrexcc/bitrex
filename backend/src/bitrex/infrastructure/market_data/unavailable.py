"""Provider used when no market data source is configured.

It fails loudly instead of fabricating prices: every snapshot raises ``MarketDataUnavailable`` and the
status endpoint reports ``UNAVAILABLE``. This is the honest behaviour required when ADR-0020 (provider
selection) has no configuration.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from bitrex.domain.errors import MarketDataUnavailable
from bitrex.domain.instruments import Instrument
from bitrex.domain.market import MarketOperationalStatus, MarketSnapshot


class UnavailableMarketDataProvider:
    @property
    def name(self) -> str:
        return "none"

    def snapshot(self, instruments: Sequence[Instrument]) -> MarketSnapshot:
        raise MarketDataUnavailable(
            "No market data provider is configured. Set BITREX_MARKET_DATA_PROVIDER."
        )

    def status(self) -> MarketOperationalStatus:
        return MarketOperationalStatus.UNAVAILABLE

    def last_update_at(self) -> datetime | None:
        return None
