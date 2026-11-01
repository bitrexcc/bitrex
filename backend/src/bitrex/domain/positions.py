"""Position entity and the mark-to-market / margin / liquidation formulas.

Adopted model (documented proposed defaults, tracked in
``backend/change-requests/2026-10-31-financial-policies.md``):

* **One-way / net** position per user+instrument (ADR-0008).
* **Isolated** margin, per position (ADR-0009).
* Linear contracts: ``notional = quantity x price x contractMultiplier`` (ADR-0010, multiplier 1).
* Unrealized PnL and liquidation price use a single price snapshot per evaluation (ADR-0011).

Formulas (all values quantised to settlement scale, ``ROUND_HALF_UP``)::

    unrealized_pnl(LONG)  = (mark - entry) x quantity x multiplier
    unrealized_pnl(SHORT) = (entry - mark) x quantity x multiplier
    initial_margin        = notional / leverage
    maintenance_margin    = notional x maintenance_margin_rate
    equity(position)      = isolated_margin + unrealized_pnl
    liquidation_price(1)  = entry x (1 - 1/leverage + mmr)      # LONG
                          = entry x (1 + 1/leverage - mmr)      # SHORT

``realized_pnl`` on the position is advisory bookkeeping; the authoritative realized amount is the
``REALIZED_PNL`` ledger transaction posted when the position is reduced.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from bitrex.domain.errors import InternalError, OrderWouldBeInvalid, PrecisionViolation
from bitrex.domain.money import (
    ZERO,
    format_money,
    is_multiple_of,
    quantize_money,
    quantize_price,
)


class PositionSide(StrEnum):
    LONG = "LONG"
    SHORT = "SHORT"

    @property
    def opposite(self) -> PositionSide:
        return PositionSide.SHORT if self is PositionSide.LONG else PositionSide.LONG


class PositionStatus(StrEnum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"
    LIQUIDATING = "LIQUIDATING"
    LIQUIDATED = "LIQUIDATED"

    @property
    def is_open(self) -> bool:
        return self in {PositionStatus.OPEN, PositionStatus.LIQUIDATING}


@dataclass
class Position:
    id: UUID
    user_id: UUID
    instrument_id: UUID
    symbol: str
    side: PositionSide
    status: PositionStatus
    quantity: Decimal
    entry_price: Decimal
    leverage: int
    margin_mode: str
    isolated_margin: Decimal
    liquidation_price: Decimal | None
    realized_pnl: Decimal
    opened_at: datetime
    updated_at: datetime
    closed_at: datetime | None
    version: int
    maintenance_margin_rate: Decimal
    price_tick_size: Decimal
    quantity_step_size: Decimal
    contract_multiplier: Decimal = Decimal(1)

    # --- valuation -------------------------------------------------------------------------

    def notional(self, price: Decimal) -> Decimal:
        return quantize_money(self.quantity * price * self.contract_multiplier)

    def unrealized_pnl(self, mark_price: Decimal) -> Decimal:
        if self.side is PositionSide.LONG:
            raw = (mark_price - self.entry_price) * self.quantity * self.contract_multiplier
        else:
            raw = (self.entry_price - mark_price) * self.quantity * self.contract_multiplier
        return quantize_money(raw)

    def maintenance_margin(self, mark_price: Decimal) -> Decimal:
        return quantize_money(self.notional(mark_price) * self.maintenance_margin_rate)

    def position_equity(self, mark_price: Decimal) -> Decimal:
        return quantize_money(self.isolated_margin + self.unrealized_pnl(mark_price))

    def is_liquidatable(self, mark_price: Decimal) -> bool:
        """A position is liquidatable when its equity falls to its maintenance margin."""

        return self.position_equity(mark_price) <= self.maintenance_margin(mark_price)

    def compute_liquidation_price(self) -> Decimal | None:
        """Static liquidation price implied by entry, leverage and the maintenance rate.

        Returns ``None`` when the formula has no positive solution (e.g. leverage 1 and a
        maintenance rate that pushes the price through zero).
        """

        inverse_leverage = Decimal(1) / Decimal(self.leverage)
        if self.side is PositionSide.LONG:
            factor = Decimal(1) - inverse_leverage + self.maintenance_margin_rate
        else:
            factor = Decimal(1) + inverse_leverage - self.maintenance_margin_rate

        if factor <= 0:
            return None
        raw = self.entry_price * factor
        if raw <= 0:
            return None
        return quantize_price(raw, self.price_tick_size)

    # --- mutation --------------------------------------------------------------------------

    def require_open(self) -> None:
        if self.status is not PositionStatus.OPEN:
            raise OrderWouldBeInvalid("The position is not open.")

    def add_exposure(
        self, quantity: Decimal, price: Decimal, margin: Decimal, now: datetime
    ) -> None:
        """Increase the position, maintaining the volume-weighted entry price and margin."""

        self.require_open()
        if quantity <= 0:
            raise PrecisionViolation("Increase quantity must be positive.")
        if not is_multiple_of(quantity, self.quantity_step_size):
            raise PrecisionViolation("Quantity violates the instrument step size.")

        total_quantity = self.quantity + quantity
        previous_value = self.entry_price * self.quantity
        self.entry_price = quantize_money((previous_value + price * quantity) / total_quantity)
        self.quantity = total_quantity
        self.isolated_margin = quantize_money(self.isolated_margin + margin)
        self.liquidation_price = self.compute_liquidation_price()
        self.updated_at = now
        self.version += 1

    def reduce_exposure(
        self,
        quantity: Decimal,
        exit_price: Decimal,
        released_margin: Decimal,
        now: datetime,
    ) -> Decimal:
        """Reduce (or fully close) the position, returning the gross realized PnL."""

        self.require_open()
        if quantity <= 0 or quantity > self.quantity:
            raise OrderWouldBeInvalid("Reduction quantity exceeds the open position size.")

        if self.side is PositionSide.LONG:
            raw_pnl = (exit_price - self.entry_price) * quantity * self.contract_multiplier
        else:
            raw_pnl = (self.entry_price - exit_price) * quantity * self.contract_multiplier
        realized = quantize_money(raw_pnl)

        self.quantity = quantize_money(self.quantity - quantity)
        self.isolated_margin = quantize_money(max(self.isolated_margin - released_margin, ZERO))
        self.realized_pnl = quantize_money(self.realized_pnl + realized)
        self.updated_at = now
        self.version += 1

        if self.quantity == 0:
            self.status = PositionStatus.CLOSED
            self.closed_at = now
            self.liquidation_price = None
        else:
            self.liquidation_price = self.compute_liquidation_price()
        return realized

    def mark_liquidating(self, now: datetime) -> None:
        if self.status is not PositionStatus.OPEN:
            raise InternalError("Only an open position can start liquidation.")
        self.status = PositionStatus.LIQUIDATING
        self.updated_at = now
        self.version += 1

    def mark_liquidated(self, now: datetime) -> None:
        if self.status not in {PositionStatus.OPEN, PositionStatus.LIQUIDATING}:
            raise InternalError("Only an open position can be liquidated.")
        self.status = PositionStatus.LIQUIDATED
        self.quantity = ZERO
        self.isolated_margin = ZERO
        self.liquidation_price = None
        self.closed_at = now
        self.updated_at = now
        self.version += 1

    # --- helpers ---------------------------------------------------------------------------

    def price_scale(self) -> int:
        exponent = self.price_tick_size.as_tuple().exponent
        return -exponent if isinstance(exponent, int) and exponent < 0 else 0

    def describe(self) -> str:
        return f"{self.side.value} {format_money(self.quantity)} {self.symbol}"
