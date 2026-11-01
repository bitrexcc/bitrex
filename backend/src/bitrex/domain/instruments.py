"""Instrument value object: tradable contract definition, precision and risk configuration.

Everything the engine needs to validate an order or value a position comes from the instrument row,
never from hardcoded constants (ADR-0010, ADR-0012). Precision is snapshotted on the order/position
at creation time so later configuration changes cannot retroactively alter history.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from bitrex.domain.errors import (
    BelowMinNotional,
    InvalidLeverage,
    PrecisionViolation,
    ValidationError,
)
from bitrex.domain.money import is_multiple_of, quantize_price


class InstrumentStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    DELISTED = "DELISTED"


class ContractType(StrEnum):
    PERPETUAL = "PERPETUAL"


class MarginMode(StrEnum):
    ISOLATED = "ISOLATED"
    CROSS = "CROSS"


@dataclass(frozen=True, slots=True)
class Instrument:
    id: UUID
    symbol: str
    base_asset: str
    quote_asset: str
    contract_type: ContractType
    status: InstrumentStatus
    price_tick_size: Decimal
    quantity_step_size: Decimal
    min_quantity: Decimal
    min_notional: Decimal
    max_leverage: int
    contract_multiplier: Decimal
    maintenance_margin_rate: Decimal
    maker_fee_rate: Decimal
    taker_fee_rate: Decimal
    margin_mode_support: tuple[MarginMode, ...]
    launch_at: datetime | None

    @property
    def is_tradable(self) -> bool:
        return self.status is InstrumentStatus.ACTIVE

    @property
    def tick_size(self) -> Decimal:
        return self.price_tick_size

    @property
    def price_scale(self) -> int:
        exponent = self.price_tick_size.as_tuple().exponent
        return -exponent if isinstance(exponent, int) and exponent < 0 else 0

    @property
    def quantity_scale(self) -> int:
        exponent = self.quantity_step_size.as_tuple().exponent
        return -exponent if isinstance(exponent, int) and exponent < 0 else 0

    def validate_leverage(self, leverage: int | None) -> int:
        """Return the effective leverage, defaulting to 1 when omitted."""

        effective = 1 if leverage is None else leverage
        if effective < 1 or effective > self.max_leverage:
            raise InvalidLeverage(
                f"Leverage must be between 1 and {self.max_leverage}.",
                details=(),
            )
        return effective

    def validate_margin_mode(self, margin_mode: MarginMode | None) -> MarginMode:
        effective = margin_mode or (
            self.margin_mode_support[0] if self.margin_mode_support else None
        )
        if effective is None or effective not in self.margin_mode_support:
            supported = ", ".join(mode.value for mode in self.margin_mode_support) or "none"
            raise ValidationError(
                f"marginMode is not supported for {self.symbol}; supported: {supported}."
            )
        return effective

    def validate_quantity(self, quantity: Decimal) -> None:
        if quantity <= 0:
            raise ValidationError("quantity must be greater than zero.")
        if quantity < self.min_quantity:
            raise ValidationError(
                f"quantity must be at least {self.min_quantity.normalize()}.",
            )
        if not is_multiple_of(quantity, self.quantity_step_size):
            raise PrecisionViolation(
                f"quantity must be a multiple of {self.quantity_step_size}.",
            )

    def validate_price(self, price: Decimal) -> None:
        if price <= 0:
            raise ValidationError("price must be greater than zero.")
        if not is_multiple_of(price, self.price_tick_size):
            raise PrecisionViolation(
                f"price must be a multiple of {self.price_tick_size}.",
            )

    def normalize_price(self, price: Decimal) -> Decimal:
        return quantize_price(price, self.price_tick_size)

    def validate_notional(self, notional: Decimal) -> None:
        if notional < self.min_notional:
            raise BelowMinNotional(
                f"notional {notional} is below the minimum {self.min_notional}.",
            )

    def notional(self, quantity: Decimal, price: Decimal) -> Decimal:
        return quantity * price * self.contract_multiplier
