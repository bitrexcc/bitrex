"""Decimal money arithmetic, quantisation and rounding policy.

Policy (ADR-0007, adopted as the documented proposed default — see
``backend/change-requests/2026-10-31-financial-policies.md``):

* Amounts, prices, quantities, fees, rates and PnL are :class:`~decimal.Decimal` everywhere.
  ``float`` is never used, including in tests and fixtures.
* Settlement money is quantised to ``MONEY_SCALE`` (8 dp) with ``ROUND_HALF_UP``.
* Rates are quantised to ``RATE_SCALE`` (8 dp) with ``ROUND_HALF_UP``.
* Prices are quantised to the instrument tick size; quantities are rounded **down** to the
  instrument step size, so a request can never create more exposure than it asked for.
* Values arriving from clients are parsed from decimal strings; scientific notation, ``NaN`` and
  ``Infinity`` are rejected rather than coerced.
"""

from __future__ import annotations

import re
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation

from bitrex.domain.errors import PrecisionViolation, ValidationError

MONEY_SCALE = 8
RATE_SCALE = 8
MONEY_QUANT = Decimal("1e-8")
RATE_QUANT = Decimal("1e-8")
ZERO = Decimal("0")

_DECIMAL_TEXT = re.compile(r"^-?(?:0|[1-9]\d*)(?:\.\d+)?$")


def parse_decimal(value: str | int | Decimal, *, field: str) -> Decimal:
    """Parse a client-supplied decimal string, rejecting formats that hide precision loss."""

    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, int) and not isinstance(value, bool):
        parsed = Decimal(value)
    elif isinstance(value, str):
        text = value.strip()
        if not _DECIMAL_TEXT.fullmatch(text):
            raise ValidationError(
                f"{field} must be a plain decimal string.",
                details=(),
            )
        try:
            parsed = Decimal(text)
        except InvalidOperation as exc:  # pragma: no cover - regex already rejects this
            raise ValidationError(f"{field} is not a valid decimal.") from exc
    else:
        raise ValidationError(f"{field} must be a decimal string.")

    if not parsed.is_finite():
        raise ValidationError(f"{field} must be a finite decimal.")
    return parsed


def quantize_money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def quantize_rate(value: Decimal) -> Decimal:
    return value.quantize(RATE_QUANT, rounding=ROUND_HALF_UP)


def quantize_price(value: Decimal, tick_size: Decimal) -> Decimal:
    """Round a price to a multiple of ``tick_size`` (nearest, half up)."""

    _require_positive_step(tick_size, field="priceTickSize")
    steps = (value / tick_size).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return (steps * tick_size).quantize(tick_size)


def round_down_to_step(value: Decimal, step: Decimal) -> Decimal:
    """Round a quantity **down** to a multiple of ``step``."""

    _require_positive_step(step, field="quantityStepSize")
    steps = (value / step).to_integral_value(rounding=ROUND_DOWN)
    return (steps * step).quantize(step)


def is_multiple_of(value: Decimal, step: Decimal) -> bool:
    if step <= 0:
        return False
    return value % step == 0


def format_decimal(value: Decimal, scale: int) -> str:
    """Render a decimal as a fixed-scale string without ever passing through ``float``."""

    quantum = Decimal(1).scaleb(-scale)
    return str(value.quantize(quantum, rounding=ROUND_HALF_UP))


def format_money(value: Decimal) -> str:
    return format_decimal(quantize_money(value), MONEY_SCALE)


def format_rate(value: Decimal) -> str:
    return format_decimal(quantize_rate(value), RATE_SCALE)


def scale_of(step: Decimal) -> int:
    """Number of decimal places implied by a step size (``0.001`` → 3)."""

    exponent = step.as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def _require_positive_step(step: Decimal, *, field: str) -> None:
    if step <= 0:
        raise PrecisionViolation(f"{field} must be greater than zero.")
