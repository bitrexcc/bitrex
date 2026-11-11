"""Order state machine, transcribed from ``docs/DATABASE.md`` section 5.6.

Transitions are the only legal mutations. Anything else raises ``InvalidOrderState``. The caller is
responsible for appending the corresponding documented event in the same transaction; this module
does not emit events (it has no event store and does not invent payloads).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final

from bitrex.domain.exceptions import InvalidOrderState, OrderNotCancellable
from bitrex.domain.value_objects import TERMINAL_ORDER_STATUSES, OrderStatus

ALLOWED_ORDER_TRANSITIONS: Final[Mapping[OrderStatus, frozenset[OrderStatus]]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.OPEN, OrderStatus.REJECTED}),
    OrderStatus.OPEN: frozenset(
        {
            OrderStatus.PARTIALLY_FILLED,
            OrderStatus.FILLED,
            OrderStatus.CANCELLED,
            OrderStatus.EXPIRED,
        }
    ),
    OrderStatus.PARTIALLY_FILLED: frozenset(
        {
            OrderStatus.PARTIALLY_FILLED,
            OrderStatus.FILLED,
            OrderStatus.CANCELLED,
            OrderStatus.EXPIRED,
        }
    ),
    OrderStatus.FILLED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
    OrderStatus.REJECTED: frozenset(),
    OrderStatus.EXPIRED: frozenset(),
}


def is_terminal(status: OrderStatus) -> bool:
    return status in TERMINAL_ORDER_STATUSES


def transition(current: OrderStatus, target: OrderStatus) -> OrderStatus:
    """Return the new status or raise. Never mutates in place."""
    if target not in ALLOWED_ORDER_TRANSITIONS[current]:
        raise InvalidOrderState(
            f"Illegal order transition: {current.value} -> {target.value}.",
            details=[
                {
                    "field": "status",
                    "issue": "illegal_transition",
                    "meta": {"from": current.value, "to": target.value},
                }
            ],
        )
    return target


def cancellable(current: OrderStatus) -> OrderStatus:
    """Cancel an order, raising the contract's specific error for a terminal order."""
    if is_terminal(current):
        raise OrderNotCancellable()
    return transition(current, OrderStatus.CANCELLED)
