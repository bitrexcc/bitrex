"""Unit tests: position PnL, margin and liquidation formulas."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from bitrex.domain.positions import Position, PositionSide, PositionStatus


def make_position(
    *,
    side: PositionSide = PositionSide.LONG,
    quantity: str = "0.100",
    entry: str = "60000.00",
    leverage: int = 5,
    margin: str = "1200.00000000",
    maintenance_rate: str = "0.005",
) -> Position:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return Position(
        id=uuid4(),
        user_id=uuid4(),
        instrument_id=uuid4(),
        symbol="BTCUSDT",
        side=side,
        status=PositionStatus.OPEN,
        quantity=Decimal(quantity),
        entry_price=Decimal(entry),
        leverage=leverage,
        margin_mode="ISOLATED",
        isolated_margin=Decimal(margin),
        liquidation_price=None,
        realized_pnl=Decimal(0),
        opened_at=now,
        updated_at=now,
        closed_at=None,
        version=1,
        maintenance_margin_rate=Decimal(maintenance_rate),
        price_tick_size=Decimal("0.10"),
        quantity_step_size=Decimal("0.001"),
        contract_multiplier=Decimal(1),
    )


def test_long_unrealized_pnl_is_positive_when_price_rises() -> None:
    position = make_position()
    assert position.unrealized_pnl(Decimal("61000.00")) == Decimal("100.00000000")
    assert position.unrealized_pnl(Decimal("59000.00")) == Decimal("-100.00000000")


def test_short_unrealized_pnl_is_inverse_of_long() -> None:
    position = make_position(side=PositionSide.SHORT)
    assert position.unrealized_pnl(Decimal("59000.00")) == Decimal("100.00000000")
    assert position.unrealized_pnl(Decimal("61000.00")) == Decimal("-100.00000000")


def test_maintenance_margin_is_notional_times_rate() -> None:
    position = make_position()
    # 0.1 BTC x 60000 = 6000 notional; 0.5% = 30
    assert position.maintenance_margin(Decimal("60000.00")) == Decimal("30.00000000")


def test_liquidation_price_for_long_and_short() -> None:
    long_position = make_position()
    # entry x (1 - 1/leverage + mmr) = 60000 x (1 - 0.2 + 0.005)
    assert long_position.compute_liquidation_price() == Decimal("48300.00")

    short_position = make_position(side=PositionSide.SHORT)
    # entry x (1 + 1/leverage - mmr) = 60000 x (1 + 0.2 - 0.005)
    assert short_position.compute_liquidation_price() == Decimal("71700.00")


def test_position_becomes_liquidatable_only_below_maintenance_margin() -> None:
    position = make_position()
    # Equity = 1200 + (price - 60000) x 0.1; maintenance = 0.1 x price x 0.005.
    # At 60000 equity is 1200 against 30 of maintenance; at 47000 equity is -100.
    assert not position.is_liquidatable(Decimal("60000.00"))
    assert not position.is_liquidatable(Decimal("55000.00"))
    assert position.is_liquidatable(Decimal("47000.00"))


def test_reduce_exposure_realizes_pnl_and_releases_margin() -> None:
    position = make_position()
    realized = position.reduce_exposure(
        Decimal("0.050"),
        Decimal("61000.00"),
        Decimal("600.00000000"),
        datetime(2026, 1, 2, tzinfo=UTC),
    )
    assert realized == Decimal("50.00000000")
    assert position.quantity == Decimal("0.050")
    assert position.isolated_margin == Decimal("600.00000000")
    assert position.realized_pnl == Decimal("50.00000000")


def test_full_reduction_closes_the_position() -> None:
    position = make_position()
    position.reduce_exposure(
        Decimal("0.100"),
        Decimal("60000.00"),
        Decimal("1200.00000000"),
        datetime(2026, 1, 2, tzinfo=UTC),
    )
    assert position.status is PositionStatus.CLOSED
    assert position.quantity == Decimal("0.00000000")
    assert position.liquidation_price is None


def test_reduction_beyond_position_size_is_rejected() -> None:
    from bitrex.domain.errors import OrderWouldBeInvalid

    position = make_position()
    with pytest.raises(OrderWouldBeInvalid):
        position.reduce_exposure(
            Decimal("0.101"),
            Decimal("60000.00"),
            Decimal("0"),
            datetime(2026, 1, 2, tzinfo=UTC),
        )
