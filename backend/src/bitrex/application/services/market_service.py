"""Market data use cases: instruments, price snapshots, provider status.

Prices come only from the configured provider. A failing provider raises; nothing is fabricated or
silently served from a previous value without a staleness flag.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from bitrex.application.config import AppConfig
from bitrex.application.pagination import (
    Page,
    build_page,
    encode_text_cursor,
    validate_limit,
)
from bitrex.application.ports.clock import IClock
from bitrex.application.ports.market_data import IMarketDataProvider
from bitrex.application.ports.repositories import IUnitOfWork
from bitrex.application.validation import validate_search_text
from bitrex.domain.errors import NotFound
from bitrex.domain.instruments import Instrument, InstrumentStatus
from bitrex.domain.market import MarketSnapshot, MarketStatusInfo


class MarketService:
    def __init__(
        self,
        *,
        uow: IUnitOfWork,
        clock: IClock,
        provider: IMarketDataProvider,
        config: AppConfig,
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._provider = provider
        self._config = config

    def list_instruments(
        self,
        *,
        statuses: Sequence[InstrumentStatus],
        q: str | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[Instrument]:
        resolved_limit = validate_limit(limit)
        search = validate_search_text(q)
        fingerprint = (
            f"instruments:{'|'.join(sorted(status.value for status in statuses))}:{search or ''}"
        )

        after: tuple[str, UUID] | None = None
        if cursor:
            from bitrex.application.pagination import decode_text_cursor

            after = decode_text_cursor(cursor, fingerprint=fingerprint)

        rows = self._uow.instruments.list_instruments(
            statuses=tuple(statuses),
            q=search,
            after=after,
            limit=resolved_limit + 1,
        )
        return build_page(
            rows,
            limit=resolved_limit,
            cursor_of=lambda item: encode_text_cursor(
                item.symbol, item.id, fingerprint=fingerprint
            ),
        )

    def active_instruments(self) -> list[Instrument]:
        return self._uow.instruments.list_tradable()

    def snapshot(self, instruments: Sequence[Instrument] | None = None) -> MarketSnapshot:
        catalogue = list(instruments) if instruments is not None else self.active_instruments()
        return self._provider.snapshot(catalogue)

    def prices(self, instrument_ids: Sequence[UUID]) -> MarketSnapshot:
        if instrument_ids:
            instruments: list[Instrument] = []
            for instrument_id in instrument_ids:
                instrument = self._uow.instruments.get(instrument_id)
                if instrument is None:
                    raise NotFound("Unknown instrument.")
                instruments.append(instrument)
        else:
            instruments = self.active_instruments()
        return self._provider.snapshot(instruments)

    def status(self) -> MarketStatusInfo:
        return MarketStatusInfo(
            status=self._provider.status(),
            provider=self._provider.name,
            last_update_at=self._provider.last_update_at(),
            trading_enabled=self._config.trading_enabled,
        )
