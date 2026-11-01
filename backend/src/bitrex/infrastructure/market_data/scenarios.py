"""Market simulation scenarios.

A scenario is a pure function ``(symbol, base_price, at) -> price``. Keeping scenarios out of the
trading engine means a new scenario (flash crash, gap, volatility burst) is a new function, not a
change to financial invariants. The same scenario, price map and clock always produce the same
sequence of quotes — the basis of deterministic replay.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from decimal import Decimal

from bitrex.domain.money import quantize_money

ScenarioPriceFunction = Callable[[str, Decimal, datetime], Decimal]


def static_scenario() -> ScenarioPriceFunction:
    def price(symbol: str, base: Decimal, at: datetime) -> Decimal:
        return base

    return price


def flash_crash_scenario(
    *,
    symbol: str,
    starts_at: datetime,
    duration: timedelta = timedelta(minutes=5),
    drawdown: Decimal = Decimal("0.25"),
) -> ScenarioPriceFunction:
    """A deterministic linear drawdown followed by recovery to the base price."""

    if drawdown <= 0 or drawdown >= 1:
        raise ValueError("drawdown must be between 0 and 1")

    def price(current_symbol: str, base: Decimal, at: datetime) -> Decimal:
        if current_symbol != symbol or at < starts_at:
            return base
        elapsed = at - starts_at
        if elapsed >= duration * 2:
            return base
        if elapsed <= duration:
            fraction = Decimal(elapsed.total_seconds()) / Decimal(duration.total_seconds())
            return quantize_money(base * (Decimal(1) - drawdown * fraction))
        fraction = Decimal((elapsed - duration).total_seconds()) / Decimal(duration.total_seconds())
        return quantize_money(base * (Decimal(1) - drawdown * (Decimal(1) - fraction)))

    return price


def price_gap_scenario(*, symbol: str, at: datetime, factor: Decimal) -> ScenarioPriceFunction:
    """An instantaneous permanent price gap from ``at`` onward."""

    def price(current_symbol: str, base: Decimal, moment: datetime) -> Decimal:
        if current_symbol == symbol and moment >= at:
            return quantize_money(base * factor)
        return base

    return price


def compose_scenarios(*scenarios: ScenarioPriceFunction) -> ScenarioPriceFunction:
    def price(symbol: str, base: Decimal, at: datetime) -> Decimal:
        value = base
        for scenario in scenarios:
            value = scenario(symbol, value, at)
        return value

    return price
