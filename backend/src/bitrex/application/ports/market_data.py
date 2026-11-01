"""Market data port.

The trading engine depends only on this interface and on normalised domain types. Provider-specific
payloads, SDKs and error shapes are translated in ``infrastructure.market_data`` (ADR-0020).

Contract:

* ``snapshot`` returns one quote per requested instrument, all taken as close to a single instant as
  the provider allows, with an explicit staleness flag.
* A provider failure raises :class:`~bitrex.domain.errors.MarketDataUnavailable`. It must never return
  fabricated, zero, or silently reused prices for an unavailable instrument.
* ``name`` never contains a URL, key, or credential.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from bitrex.domain.instruments import Instrument
from bitrex.domain.market import MarketOperationalStatus, MarketSnapshot


class IMarketDataProvider(Protocol):
    @property
    def name(self) -> str: ...

    def snapshot(self, instruments: Sequence[Instrument]) -> MarketSnapshot: ...

    def status(self) -> MarketOperationalStatus: ...

    def last_update_at(self) -> datetime | None: ...
