"""Order state machine (``docs/DATABASE.md`` section 5.6)."""

from __future__ import annotations

import pytest

from bitrex.domain.exceptions import InvalidOrderState, OrderNotCancellable
from bitrex.domain.state_machines import cancellable, is_terminal, transition
from bitrex.domain.value_objects import TERMINAL_ORDER_STATUSES, OrderStatus


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (OrderStatus.PENDING, OrderStatus.OPEN),
        (OrderStatus.PENDING, OrderStatus.REJECTED),
        (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED),
        (OrderStatus.OPEN, OrderStatus.FILLED),
        (OrderStatus.OPEN, OrderStatus.CANCELLED),
        (OrderStatus.OPEN, OrderStatus.EXPIRED),
        (OrderStatus.PARTIALLY_FILLED, OrderStatus.PARTIALLY_FILLED),
        (OrderStatus.PARTIALLY_FILLED, OrderStatus.FILLED),
        (OrderStatus.PARTIALLY_FILLED, OrderStatus.CANCELLED),
    ],
)
def test_legal_transitions(current: OrderStatus, target: OrderStatus) -> None:
    assert transition(current, target) is target


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (OrderStatus.PENDING, OrderStatus.FILLED),
        (OrderStatus.OPEN, OrderStatus.OPEN),
        (OrderStatus.FILLED, OrderStatus.CANCELLED),
        (OrderStatus.CANCELLED, OrderStatus.OPEN),
        (OrderStatus.REJECTED, OrderStatus.PARTIALLY_FILLED),
        (OrderStatus.EXPIRED, OrderStatus.FILLED),
    ],
)
def test_illegal_transitions_raise(current: OrderStatus, target: OrderStatus) -> None:
    with pytest.raises(InvalidOrderState):
        transition(current, target)


def test_terminal_states_have_no_outgoing_transitions() -> None:
    assert {
        OrderStatus.FILLED,
        OrderStatus.CANCELLED,
        OrderStatus.REJECTED,
        OrderStatus.EXPIRED,
    } == TERMINAL_ORDER_STATUSES
    for status in TERMINAL_ORDER_STATUSES:
        assert is_terminal(status)
        with pytest.raises(OrderNotCancellable):
            cancellable(status)


def test_cancelling_a_live_order_is_allowed() -> None:
    assert cancellable(OrderStatus.OPEN) is OrderStatus.CANCELLED
    assert cancellable(OrderStatus.PARTIALLY_FILLED) is OrderStatus.CANCELLED
