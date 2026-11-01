"""Order entity and its state machine.

An order is an **intent**. It is not an execution (that is a fill) and not exposure (that is a
position). ``docs/API.md`` §7.4 fixes the statuses; this module is the only place that may change an
order's status, so illegal transitions fail loudly instead of corrupting state.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from bitrex.domain.errors import OrderNotCancelable
from bitrex.domain.market import TriggerBy
from bitrex.domain.money import quantize_money


class OrderType(StrEnum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_MARKET = "STOP_MARKET"
    STOP_LIMIT = "STOP_LIMIT"
    TAKE_PROFIT_MARKET = "TAKE_PROFIT_MARKET"
    TAKE_PROFIT_LIMIT = "TAKE_PROFIT_LIMIT"

    @property
    def is_market(self) -> bool:
        return self in {OrderType.MARKET, OrderType.STOP_MARKET, OrderType.TAKE_PROFIT_MARKET}

    @property
    def is_trigger(self) -> bool:
        return self in {
            OrderType.STOP_MARKET,
            OrderType.STOP_LIMIT,
            OrderType.TAKE_PROFIT_MARKET,
            OrderType.TAKE_PROFIT_LIMIT,
        }

    @property
    def requires_price(self) -> bool:
        return self in {OrderType.LIMIT, OrderType.STOP_LIMIT, OrderType.TAKE_PROFIT_LIMIT}

    @property
    def is_take_profit(self) -> bool:
        return self in {OrderType.TAKE_PROFIT_MARKET, OrderType.TAKE_PROFIT_LIMIT}


class OrderSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"

    @property
    def opposite(self) -> OrderSide:
        return OrderSide.SELL if self is OrderSide.BUY else OrderSide.BUY


class PositionSide(StrEnum):
    LONG = "LONG"
    SHORT = "SHORT"
    BOTH = "BOTH"


class OrderStatus(StrEnum):
    PENDING_TRIGGER = "PENDING_TRIGGER"
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"

    @property
    def is_terminal(self) -> bool:
        return self in {
            OrderStatus.FILLED,
            OrderStatus.CANCELED,
            OrderStatus.REJECTED,
            OrderStatus.EXPIRED,
        }

    @property
    def is_working(self) -> bool:
        return self in {OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED}


class TimeInForce(StrEnum):
    GTC = "GTC"
    IOC = "IOC"
    FOK = "FOK"


@dataclass
class Order:
    id: UUID
    user_id: UUID
    instrument_id: UUID
    symbol: str
    type: OrderType
    side: OrderSide
    position_side: PositionSide
    status: OrderStatus
    quantity: Decimal
    filled_quantity: Decimal
    reduce_only: bool
    time_in_force: TimeInForce
    price: Decimal | None
    trigger_price: Decimal | None
    trigger_by: TriggerBy | None
    client_order_id: str | None
    leverage: int | None
    margin_mode: str | None
    average_fill_price: Decimal | None
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime
    canceled_at: datetime | None = None
    filled_at: datetime | None = None
    triggered_at: datetime | None = None
    parent_order_id: UUID | None = None
    position_id: UUID | None = None
    version: int = 1
    #: Internal bookkeeping: margin currently held for this (opening) order. Not part of the wire
    #: contract. It is the authoritative amount to release when the order is canceled.
    reserved_margin: Decimal = Decimal(0)

    # --- derived ---------------------------------------------------------------------------

    @property
    def remaining(self) -> Decimal:
        return quantize_money(self.quantity - self.filled_quantity)

    @property
    def is_terminal(self) -> bool:
        return self.status.is_terminal

    @property
    def is_working(self) -> bool:
        return self.status.is_working

    @property
    def is_trigger(self) -> bool:
        return self.type.is_trigger

    # --- transitions -----------------------------------------------------------------------

    def activate_trigger(self, now: datetime) -> None:
        """``PENDING_TRIGGER`` → ``OPEN`` when the trigger condition is satisfied."""

        if self.status is not OrderStatus.PENDING_TRIGGER:
            raise OrderNotCancelable("Only a pending trigger order can be activated.")
        self.status = OrderStatus.OPEN
        self.triggered_at = now
        self.updated_at = now
        self.version += 1

    def apply_fill(self, quantity: Decimal, price: Decimal, now: datetime) -> None:
        """Apply an execution, maintaining the volume-weighted average fill price."""

        if self.is_terminal:
            raise OrderNotCancelable("A terminal order cannot be filled.")
        if quantity <= 0 or quantity > self.remaining:
            raise OrderNotCancelable("Fill quantity exceeds the order's remaining quantity.")

        previous_value = (self.average_fill_price or Decimal(0)) * self.filled_quantity
        new_filled = self.filled_quantity + quantity
        self.average_fill_price = quantize_money((previous_value + quantity * price) / new_filled)
        self.filled_quantity = new_filled
        self.updated_at = now
        self.version += 1

        if self.remaining == 0:
            self.status = OrderStatus.FILLED
            self.filled_at = now
        else:
            self.status = OrderStatus.PARTIALLY_FILLED

    def cancel(self, now: datetime) -> None:
        if self.status is OrderStatus.CANCELED:
            # Cancelling is idempotent (documented choice, API.md §12): a repeat is a no-op.
            self.updated_at = now
            return
        if self.is_terminal:
            raise OrderNotCancelable(f"An order in status {self.status.value} cannot be canceled.")
        self.status = OrderStatus.CANCELED
        self.canceled_at = now
        self.updated_at = now
        self.version += 1

    def reject(self, reason: str, now: datetime) -> None:
        if self.is_terminal:
            raise OrderNotCancelable("A terminal order cannot be rejected.")
        self.status = OrderStatus.REJECTED
        self.rejection_reason = reason
        self.updated_at = now
        self.version += 1

    def expire(self, now: datetime) -> None:
        if self.is_terminal:
            raise OrderNotCancelable("A terminal order cannot expire.")
        self.status = OrderStatus.EXPIRED
        self.updated_at = now
        self.version += 1


def trigger_condition_met(order: Order, reference_price: Decimal) -> bool:
    """Evaluate a stop / take-profit trigger against one reference price.

    Stop semantics are breakout semantics (a protective stop on a long is a SELL below the market);
    take-profit semantics are the mirror image. Evaluated only by the backend, against the price
    selected by ``triggerBy`` (ADR-0011).
    """

    trigger_price = order.trigger_price
    if trigger_price is None:
        return False

    if order.type.is_take_profit:
        return (
            reference_price <= trigger_price
            if order.side is OrderSide.BUY
            else reference_price >= trigger_price
        )
    return (
        reference_price >= trigger_price
        if order.side is OrderSide.BUY
        else reference_price <= trigger_price
    )


def is_marketable(order: Order, reference_price: Decimal) -> bool:
    """Whether a resting limit order can execute at ``reference_price``."""

    if order.price is None:
        return False
    if order.side is OrderSide.BUY:
        return reference_price <= order.price
    return reference_price >= order.price
