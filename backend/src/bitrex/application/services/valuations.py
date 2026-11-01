"""Shared account valuation.

``equity = collateral + reserved margin + unrealized PnL`` — computed once, at read time. Unrealized
PnL is never posted to the ledger, so it cannot be double counted (``docs/ARCHITECTURE.md`` §6).

``freeMargin`` is defined here as ``equity - reservedMargin``: the reserved margin *is* the used
margin. Documented in ``backend/change-requests/2026-10-31-financial-policies.md`` because
``docs/API.md`` leaves the exact formula (ADR-0012) open.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from bitrex.application.config import AppConfig
from bitrex.application.dto import BalanceSnapshot
from bitrex.application.ports.repositories import IUnitOfWork
from bitrex.domain.errors import MarketDataStale
from bitrex.domain.instruments import Instrument
from bitrex.domain.market import PriceSource, Quote
from bitrex.domain.money import ZERO, quantize_money
from bitrex.domain.positions import Position


def unrealized_total(
    positions: Sequence[Position], quotes: dict[str, Quote]
) -> tuple[Decimal, PriceSource]:
    """Sum unrealized PnL across open positions using one consistent price snapshot."""

    total = ZERO
    source = PriceSource.NONE

    for position in positions:
        quote = quotes.get(position.symbol)
        price = quote.reference_price if quote is not None else None
        if price is None or quote is None or quote.is_stale:
            raise MarketDataStale(
                f"Unrealized PnL cannot be computed without a fresh price for {position.symbol}."
            )
        total = total + position.unrealized_pnl(price)
        if quote.price_source is PriceSource.MARK:
            source = PriceSource.MARK if source is not PriceSource.LAST else source
        else:
            source = PriceSource.LAST

    return quantize_money(total), source


def build_balance_snapshot(
    *,
    uow: IUnitOfWork,
    user_id: UUID,
    config: AppConfig,
    positions: Sequence[Position],
    quotes: dict[str, Quote],
    as_of: datetime,
) -> BalanceSnapshot:
    balances = uow.ledger.balances(user_id, config.settlement_asset)

    unrealized, source = unrealized_total(positions, quotes)
    equity = quantize_money(balances.collateral + balances.reserved_margin + unrealized)
    free_margin = quantize_money(equity - balances.reserved_margin)

    return BalanceSnapshot(
        settlement_asset=config.settlement_asset,
        collateral_balance=balances.collateral,
        reserved_margin=balances.reserved_margin,
        unrealized_pnl=unrealized,
        equity=equity,
        free_margin=free_margin,
        realized_pnl_total=balances.realized_pnl,
        as_of=as_of,
        price_source=source,
    )


def quote_map(quotes: Sequence[Quote]) -> dict[str, Quote]:
    return {quote.symbol: quote for quote in quotes}


def instrument_symbols(instruments: Sequence[Instrument]) -> list[str]:
    return [instrument.symbol for instrument in instruments]
