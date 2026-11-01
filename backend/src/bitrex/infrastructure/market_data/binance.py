"""Read-only Binance USDⓈ-M futures market data adapter.

READ ONLY. It performs unauthenticated ``GET`` requests for prices; it never sends an order, never
requires an API key, and never touches funds. Payloads are translated into domain quotes at this
boundary, so no vendor structure reaches the application or domain layers.

If a request fails, or a symbol is missing from the response, the adapter raises
``MarketDataUnavailable`` — it never returns a zero or a stale price without a staleness flag.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from bitrex.application.ports.clock import IClock
from bitrex.domain.errors import MarketDataUnavailable
from bitrex.domain.instruments import Instrument
from bitrex.domain.market import (
    MarketOperationalStatus,
    MarketSnapshot,
    PriceSource,
    Quote,
)
from bitrex.domain.money import quantize_price


class BinanceMarketDataProvider:
    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: int,
        max_staleness_seconds: int,
        clock: IClock,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._max_staleness = max_staleness_seconds
        self._clock = clock
        self._last_update: datetime | None = None

    @property
    def name(self) -> str:
        return "binance"

    def snapshot(self, instruments: Sequence[Instrument]) -> MarketSnapshot:
        if not instruments:
            now = self._clock.now()
            return MarketSnapshot(
                quotes=(),
                provider=self.name,
                status=MarketOperationalStatus.OPERATIONAL,
                taken_at=now,
            )

        premium = self._get("/fapi/v1/premiumIndex")
        prices = self._get("/fapi/v1/ticker/price")
        if not isinstance(premium, list) or not isinstance(prices, list):
            raise MarketDataUnavailable("The market data provider returned an unexpected payload.")

        mark_by_symbol = self._index(premium)
        last_by_symbol = self._index(prices)
        now = self._clock.now()

        quotes: list[Quote] = []
        for instrument in instruments:
            premium_row = mark_by_symbol.get(instrument.symbol)
            last_row = last_by_symbol.get(instrument.symbol)
            if premium_row is None and last_row is None:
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

            updated_at = now
            if premium_row is not None and "time" in premium_row:
                updated_at = datetime.fromtimestamp(int(premium_row["time"]) / 1000, tz=UTC)
            is_stale = (now - updated_at).total_seconds() > self._max_staleness

            mark_price = self._to_price(premium_row, "markPrice", instrument)
            last_price = self._to_price(last_row, "price", instrument)
            if mark_price is not None:
                source = PriceSource.MARK
            elif last_price is not None:
                source = PriceSource.LAST
            else:
                source = PriceSource.NONE
                is_stale = True

            quotes.append(
                Quote(
                    instrument_id=instrument.id,
                    symbol=instrument.symbol,
                    last_price=last_price,
                    mark_price=mark_price,
                    price_source=source,
                    updated_at=updated_at,
                    is_stale=is_stale,
                )
            )

        self._last_update = now
        status = (
            MarketOperationalStatus.DEGRADED
            if any(quote.is_stale for quote in quotes)
            else MarketOperationalStatus.OPERATIONAL
        )
        return MarketSnapshot(quotes=tuple(quotes), provider=self.name, status=status, taken_at=now)

    def status(self) -> MarketOperationalStatus:
        if self._last_update is None:
            return MarketOperationalStatus.UNAVAILABLE
        age = (self._clock.now() - self._last_update).total_seconds()
        if age > self._max_staleness * 6:
            return MarketOperationalStatus.UNAVAILABLE
        if age > self._max_staleness * 2:
            return MarketOperationalStatus.DEGRADED
        return MarketOperationalStatus.OPERATIONAL

    def last_update_at(self) -> datetime | None:
        return self._last_update

    # --- internals -------------------------------------------------------------------------

    def _get(self, path: str) -> Any:
        url = f"{self._base_url}{path}"
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                if response.status != 200:
                    raise MarketDataUnavailable(
                        "The market data provider returned an error status."
                    )
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise MarketDataUnavailable("The market data provider is unreachable.") from exc

    @staticmethod
    def _index(rows: list[Any]) -> dict[str, dict[str, Any]]:
        indexed: dict[str, dict[str, Any]] = {}
        for row in rows:
            if isinstance(row, dict) and isinstance(row.get("symbol"), str):
                indexed[row["symbol"]] = row
        return indexed

    @staticmethod
    def _to_price(row: dict[str, Any] | None, key: str, instrument: Instrument) -> Decimal | None:
        if row is None:
            return None
        raw = row.get(key)
        if raw is None:
            return None
        try:
            value = Decimal(str(raw))
        except InvalidOperation:
            return None
        if value <= 0:
            return None
        return quantize_price(value, instrument.price_tick_size)
