"""Account read use cases: virtual account, derived balance, append-only ledger history."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from bitrex.application.config import AppConfig
from bitrex.application.dto import BalanceSnapshot, PricedPosition
from bitrex.application.pagination import (
    Page,
    build_page,
    decode_time_cursor,
    encode_time_cursor,
    validate_limit,
)
from bitrex.application.ports.clock import IClock
from bitrex.application.ports.market_data import IMarketDataProvider
from bitrex.application.ports.repositories import IUnitOfWork, LedgerFilter
from bitrex.application.services.valuations import build_balance_snapshot, quote_map
from bitrex.application.validation import validate_window
from bitrex.domain.accounts import Account
from bitrex.domain.errors import MarketDataStale, NotFound
from bitrex.domain.ledger import EntryType, LedgerEntry, LedgerReferenceType
from bitrex.domain.market import Quote
from bitrex.domain.money import ZERO, quantize_money
from bitrex.domain.positions import Position


class AccountService:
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

    def get_account(self, user_id: UUID) -> Account:
        account = self._uow.accounts.get_for_user(user_id)
        if account is None:
            raise NotFound("No virtual account exists for this user.")
        return account

    def balance(self, user_id: UUID) -> BalanceSnapshot:
        positions = self._uow.positions.list_open_for_user(user_id)
        quotes = self._quotes_for(positions)
        return build_balance_snapshot(
            uow=self._uow,
            user_id=user_id,
            config=self._config,
            positions=positions,
            quotes=quotes,
            as_of=self._clock.now(),
        )

    def priced_positions(self, positions: list[Position]) -> list[PricedPosition]:
        quotes = self._quotes_for(positions)
        priced: list[PricedPosition] = []
        for position in positions:
            quote = quotes.get(position.symbol)
            price = quote.reference_price if quote is not None else None
            if price is None:
                priced.append(
                    PricedPosition(
                        position=position,
                        mark_price=None,
                        unrealized_pnl=ZERO,
                        notional=ZERO,
                        maintenance_margin=ZERO,
                    )
                )
                continue
            priced.append(
                PricedPosition(
                    position=position,
                    mark_price=price,
                    unrealized_pnl=position.unrealized_pnl(price),
                    notional=position.notional(price),
                    maintenance_margin=position.maintenance_margin(price),
                )
            )
        return priced

    def ledger(
        self,
        user_id: UUID,
        *,
        entry_types: list[EntryType],
        reference_type: LedgerReferenceType | None,
        posted_from: str | None,
        posted_to: str | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[LedgerEntry]:
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"ledger:{'|'.join(sorted(entry.value for entry in entry_types))}:"
            f"{reference_type.value if reference_type else ''}:{posted_from or ''}:{posted_to or ''}"
        )

        start = datetime.fromisoformat(posted_from) if posted_from else None
        end = datetime.fromisoformat(posted_to) if posted_to else None
        if start or end:
            validate_window(start, end, max_days=366, now=self._clock.now())

        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None
        rows = self._uow.ledger.list_entries(
            LedgerFilter(
                user_id=user_id,
                entry_types=tuple(entry_types),
                reference_type=reference_type,
                posted_from=start,
                posted_to=end,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        return build_page(
            rows,
            limit=resolved_limit,
            cursor_of=lambda entry: encode_time_cursor(
                entry.posted_at, entry.id, fingerprint=fingerprint
            ),
        )

    # --- internals -------------------------------------------------------------------------

    def _quotes_for(self, positions: list[Position]) -> dict[str, Quote]:
        if not positions:
            return {}
        instruments = []
        for position in positions:
            instrument = self._uow.instruments.get(position.instrument_id)
            if instrument is not None:
                instruments.append(instrument)
        if not instruments:
            raise MarketDataStale("Positions reference instruments that are no longer configured.")
        return quote_map(self._provider.snapshot(instruments).quotes)

    def maintenance_requirement(
        self, positions: list[Position], quotes: dict[str, Quote]
    ) -> Decimal:
        total = ZERO
        for position in positions:
            quote = quotes.get(position.symbol)
            price = quote.reference_price if quote is not None else None
            if price is not None:
                total = total + position.maintenance_margin(price)
        return quantize_money(total)
