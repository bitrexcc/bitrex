"""Pure value objects, decimal policy and enumerations.

No framework imports, no I/O, no clock reads, no randomness. Everything here is stdlib +
``Decimal``. IDs and timestamps are supplied by the caller (Application/Infrastructure), never
generated here: ``backend/AGENTS.md`` section 3.1 requires all time to come from an injected
``IClock``.

Rounding policy follows ``docs/DECISIONS.md`` ADR-008, which is **PROPOSED**, not approved. The
implementation below is deliberately isolated in this module so that a PO decision on scale or
rounding mode is a reversible, one-module change. Nothing here should be described as approved
financial policy.

  * prices/fees/PnL/margin -> 8 decimals, ROUND_HALF_UP
  * rates -> 10 decimals, ROUND_HALF_UP
  * quantities -> rounded DOWN to the instrument step, never up
  * intermediate arithmetic keeps full Decimal precision; rounding happens at
    fill / ledger-posting / serialization boundaries only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from enum import StrEnum
from typing import Final

from bitrex.domain.exceptions import ValidationError

MONEY_SCALE: Final[int] = 8
RATE_SCALE: Final[int] = 10
MONEY_QUANTUM: Final[Decimal] = Decimal(1).scaleb(-MONEY_SCALE)
RATE_QUANTUM: Final[Decimal] = Decimal(1).scaleb(-RATE_SCALE)
ZERO: Final[Decimal] = Decimal(0)
ONE: Final[Decimal] = Decimal(1)

_DECIMAL_TEXT: Final[re.Pattern[str]] = re.compile(r"^-?\d+(?:\.\d+)?$")

#: The only feature keys in the contract: ``docs/API.md`` section 9.1 (ADR-018, ACCEPTED).
#: Feature *flag* keys are deliberately not listed here: ADR-019 requires flags to be
#: database-backed, so hardcoding a key set in the domain would be a second source of truth.
KNOWN_FEATURES: Final[tuple[str, ...]] = (
    "trading.place_order",
    "trading.close_position",
    "admin.access",
)


class AccountStatus(StrEnum):
    ACTIVE = "active"
    BLOCKED = "blocked"
    CLOSED = "closed"


class InstrumentStatus(StrEnum):
    TRADING = "trading"
    REDUCE_ONLY = "reduce_only"
    HALTED = "halted"


class OrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


class OrderType(StrEnum):
    MARKET = "market"
    LIMIT = "limit"


class OrderStatus(StrEnum):
    """``docs/DATABASE.md`` section 5.6 state machine."""

    PENDING = "pending"
    OPEN = "open"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"


class TimeInForce(StrEnum):
    GTC = "GTC"
    IOC = "IOC"
    FOK = "FOK"


class PositionSide(StrEnum):
    LONG = "long"
    SHORT = "short"


class PositionStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    LIQUIDATED = "liquidated"


class MarginMode(StrEnum):
    ISOLATED = "isolated"
    CROSS = "cross"


class TriggerBy(StrEnum):
    MARK = "mark"
    LAST = "last"


class LiquidityRole(StrEnum):
    MAKER = "maker"
    TAKER = "taker"


class Direction(StrEnum):
    DEBIT = "debit"
    CREDIT = "credit"


class LedgerAccountKind(StrEnum):
    """``docs/ARCHITECTURE.md`` section 6.2. Exact taxonomy is PROPOSED (ADR-015)."""

    WALLET = "WALLET"
    AVAILABLE = "AVAILABLE"
    RESERVED_MARGIN = "RESERVED_MARGIN"
    FEES = "FEES"
    REALIZED_PNL = "REALIZED_PNL"
    FUNDING = "FUNDING"
    LIQUIDATION = "LIQUIDATION"
    FAUCET = "FAUCET"


class LedgerEntryType(StrEnum):
    """``docs/API.md`` section 7.3. Taxonomy is PROPOSED (ADR-015)."""

    INITIAL_BALANCE = "initial_balance"
    MARGIN_RESERVED = "margin_reserved"
    MARGIN_RELEASED = "margin_released"
    REALIZED_PNL = "realized_pnl"
    FEE = "fee"
    FUNDING = "funding"
    LIQUIDATION_ADJUSTMENT = "liquidation_adjustment"
    CORRECTION = "correction"


class SubscriptionStatus(StrEnum):
    ACTIVE = "active"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class ActorType(StrEnum):
    USER = "user"
    ADMIN = "admin"
    SYSTEM = "system"


TERMINAL_ORDER_STATUSES: Final[frozenset[OrderStatus]] = frozenset(
    {
        OrderStatus.FILLED,
        OrderStatus.CANCELLED,
        OrderStatus.REJECTED,
        OrderStatus.EXPIRED,
    }
)


def to_decimal(value: object, *, field: str = "value") -> Decimal:
    """Build a finite Decimal from a string/int/Decimal. ``float`` is rejected outright."""
    if isinstance(value, (bool, float)):
        raise TypeError("float is forbidden in a money path; use a decimal string")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, str):
        if not _DECIMAL_TEXT.fullmatch(value):
            raise ValidationError(
                "Invalid decimal literal.",
                details=[{"field": field, "issue": "invalid_decimal"}],
            )
        result = Decimal(value)
    else:
        raise TypeError(f"cannot convert {type(value).__name__} to Decimal")
    if not result.is_finite():
        raise ValidationError(
            "Decimal must be finite.",
            details=[{"field": field, "issue": "not_finite"}],
        )
    return result


def money(value: object) -> Decimal:
    """Round a monetary amount to 8 decimals, HALF_UP (ADR-008 PROPOSED)."""
    try:
        return to_decimal(value).quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValidationError("Monetary value is out of range.") from exc


def rate(value: object) -> Decimal:
    """Round a rate to 10 decimals, HALF_UP (ADR-008 PROPOSED)."""
    try:
        return to_decimal(value).quantize(RATE_QUANTUM, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValidationError("Rate is out of range.") from exc


def round_down_to_step(value: object, step: Decimal) -> Decimal:
    """Quantities round DOWN to the instrument step, never granting extra size."""
    step_value = to_decimal(step)
    if step_value <= ZERO:
        raise ValidationError("stepSize must be positive.")
    units = (to_decimal(value) / step_value).to_integral_value(rounding=ROUND_DOWN)
    return money(units * step_value)


def round_to_tick(value: object, tick: Decimal) -> Decimal:
    tick_value = to_decimal(tick)
    if tick_value <= ZERO:
        raise ValidationError("tickSize must be positive.")
    units = (to_decimal(value) / tick_value).to_integral_value(rounding=ROUND_HALF_UP)
    return money(units * tick_value)


def plain(value: object) -> str:
    """Serialize a Decimal in plain notation, never scientific, at least 2 decimals."""
    text = format(to_decimal(value), "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if "." not in text:
        return text + ".00"
    integer, fraction = text.split(".", 1)
    return f"{integer}.{fraction.ljust(2, '0')}" if len(fraction) < 2 else text


def utc_iso(value: datetime) -> str:
    """ISO-8601 UTC with millisecond precision and a literal Z suffix (API section 2.7)."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    utc = value.astimezone(UTC)
    return utc.strftime("%Y-%m-%dT%H:%M:%S.") + f"{utc.microsecond // 1000:03d}Z"


def is_utc(value: datetime) -> bool:
    """True when ``value`` is timezone-aware and already in UTC."""
    return value.tzinfo is not None and value.utcoffset() == UTC.utcoffset(None)


@dataclass(frozen=True, slots=True)
class Money:
    value: Decimal

    @classmethod
    def parse(cls, value: object) -> Money:
        return cls(money(value))

    def plain(self) -> str:
        return plain(self.value)


@dataclass(frozen=True, slots=True)
class Price:
    value: Decimal

    @classmethod
    def parse(cls, value: object) -> Price:
        return cls(money(value))

    def plain(self) -> str:
        return plain(self.value)


@dataclass(frozen=True, slots=True)
class Quantity:
    value: Decimal

    @classmethod
    def parse(cls, value: object, step: Decimal) -> Quantity:
        return cls(round_down_to_step(value, step))

    def plain(self) -> str:
        return plain(self.value)


@dataclass(frozen=True, slots=True)
class Leverage:
    value: int

    def __post_init__(self) -> None:
        if self.value < 1:
            raise ValidationError("Leverage must be at least 1.")


@dataclass(frozen=True, slots=True)
class Rate:
    value: Decimal

    @classmethod
    def parse(cls, value: object) -> Rate:
        return cls(rate(value))

    def plain(self) -> str:
        return plain(self.value)
