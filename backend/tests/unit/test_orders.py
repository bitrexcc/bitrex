"""Unit tests: the order state machine only allows documented transitions (API.md 7.4)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from bitrex.domain.errors import OrderNotCancelable
from bitrex.domain.market import TriggerBy
from bitrex.domain.orders import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionSide,
    TimeInForce,
)


def make_order(*, quantity: str = "0.100", status: OrderStatus = OrderStatus.OPEN) -> Order:
    now = datetime(2026, 1, 1, tzinfo=UTC)
    return Order(
        id=uuid4(),
        user_id=uuid4(),
        instrument_id=uuid4(),
        symbol="BTCUSDT",
        type=OrderType.LIMIT,
        side=OrderSide.BUY,
        position_side=PositionSide.LONG,
        status=status,
        quantity=Decimal(quantity),
        filled_quantity=Decimal(0),
        reduce_only=False,
        time_in_force=TimeInForce.GTC,
        price=Decimal("60000.00"),
        trigger_price=None,
        trigger_by=None,
        client_order_id="client-1",
        leverage=5,
        margin_mode="ISOLATED",
        average_fill_price=None,
        rejection_reason=None,
        created_at=now,
        updated_at=now,
    )


def test_partial_fill_keeps_the_order_working_and_averages_the_price() -> None:
    order = make_order()
    now = datetime(2026, 1, 1, 0, 1, tzinfo=UTC)
    order.apply_fill(Decimal("0.040"), Decimal("60000.00"), now)
    assert order.status is OrderStatus.PARTIALLY_FILLED
    assert order.remaining == Decimal("0.06000000")

    order.apply_fill(Decimal("0.060"), Decimal("61000.00"), now)
    assert order.status.value == OrderStatus.FILLED.value
    assert order.filled_at is not None
    # (0.04 x 60000 + 0.06 x 61000) / 0.1 = 60600
    assert order.average_fill_price == Decimal("60600.00000000")


def test_overfill_is_rejected() -> None:
    order = make_order()
    with pytest.raises(OrderNotCancelable):
        order.apply_fill(Decimal("0.101"), Decimal("60000.00"), datetime(2026, 1, 1, tzinfo=UTC))


def test_filling_a_canceled_order_is_rejected() -> None:
    order = make_order()
    order.cancel(datetime(2026, 1, 1, tzinfo=UTC))
    with pytest.raises(OrderNotCancelable):
        order.apply_fill(Decimal("0.01"), Decimal("60000.00"), datetime(2026, 1, 1, tzinfo=UTC))


def test_cancel_is_idempotent_but_not_allowed_after_fill() -> None:
    order = make_order()
    now = datetime(2026, 1, 1, tzinfo=UTC)
    order.cancel(now)
    version = order.version
    order.cancel(now)  # repeat is a no-op, not an error
    assert order.status is OrderStatus.CANCELED
    assert order.version == version

    filled = make_order()
    filled.apply_fill(Decimal("0.100"), Decimal("60000.00"), now)
    with pytest.raises(OrderNotCancelable):
        filled.cancel(now)


def test_trigger_activation_requires_pending_status() -> None:
    pending = make_order(status=OrderStatus.PENDING_TRIGGER)
    pending.trigger_by = TriggerBy.MARK_PRICE
    pending.trigger_price = Decimal("61000.00")
    pending.activate_trigger(datetime(2026, 1, 1, tzinfo=UTC))
    assert pending.status is OrderStatus.OPEN

    with pytest.raises(OrderNotCancelable):
        pending.activate_trigger(datetime(2026, 1, 1, tzinfo=UTC))
