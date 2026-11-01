"""Unit tests: decimal parsing, quantisation and rounding policy (ADR-0007)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from bitrex.domain.errors import PrecisionViolation, ValidationError
from bitrex.domain.money import (
    format_money,
    is_multiple_of,
    parse_decimal,
    quantize_money,
    quantize_price,
    round_down_to_step,
    scale_of,
)


def test_parse_decimal_accepts_plain_decimal_strings() -> None:
    assert parse_decimal("0.050", field="quantity") == Decimal("0.050")
    assert parse_decimal("-17.25", field="amount") == Decimal("-17.25")
    assert parse_decimal("65000", field="price") == Decimal("65000")


@pytest.mark.parametrize(
    "value",
    ["", "  ", "1e5", "NaN", "Infinity", "0x10", "1,000", ".5", "+5", "5."],
)
def test_parse_decimal_rejects_invalid_and_lossy_formats(value: str) -> None:
    with pytest.raises(ValidationError):
        parse_decimal(value, field="price")


def test_parse_decimal_rejects_floats() -> None:
    with pytest.raises(ValidationError):
        parse_decimal(0.1, field="quantity")  # type: ignore[arg-type]


def test_quantize_money_uses_half_up_at_eight_places() -> None:
    assert quantize_money(Decimal("0.000000005")) == Decimal("0.00000001")
    assert quantize_money(Decimal("0.000000004")) == Decimal("0.00000000")
    assert format_money(Decimal("1.5")) == "1.50000000"


def test_quantize_price_rounds_to_tick_size() -> None:
    assert quantize_price(Decimal("65032.55"), Decimal("0.10")) == Decimal("65032.60")
    assert quantize_price(Decimal("65032.54"), Decimal("0.10")) == Decimal("65032.50")


def test_quantize_price_rejects_zero_tick() -> None:
    with pytest.raises(PrecisionViolation):
        quantize_price(Decimal("10"), Decimal("0"))


def test_round_down_to_step_never_over_allocates() -> None:
    assert round_down_to_step(Decimal("0.0019"), Decimal("0.001")) == Decimal("0.001")
    assert round_down_to_step(Decimal("1.99"), Decimal("1")) == Decimal("1")


def test_is_multiple_of_step() -> None:
    assert is_multiple_of(Decimal("0.050"), Decimal("0.001"))
    assert not is_multiple_of(Decimal("0.0005"), Decimal("0.001"))


def test_scale_of_step() -> None:
    assert scale_of(Decimal("0.001")) == 3
    assert scale_of(Decimal("1")) == 0
