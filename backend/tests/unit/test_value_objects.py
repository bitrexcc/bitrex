"""Decimal, precision and serialization boundaries (ADR-008, PROPOSED).

These are the highest-value unit tests in the backend: a rounding bug here moves money.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from bitrex.domain.exceptions import ValidationError
from bitrex.domain.value_objects import (
    Leverage,
    Money,
    Price,
    Quantity,
    Rate,
    is_utc,
    money,
    plain,
    rate,
    round_down_to_step,
    round_to_tick,
    to_decimal,
    utc_iso,
)


def test_float_is_rejected_in_a_money_path() -> None:
    with pytest.raises(TypeError):
        to_decimal(0.1)
    with pytest.raises(TypeError):
        to_decimal(True)


@pytest.mark.parametrize("literal", ["1e-8", "+1.0", "1,000", " 1", "1.0 ", "$1", "NaN", "Inf"])
def test_non_plain_decimal_literals_are_rejected(literal: str) -> None:
    with pytest.raises((ValidationError, TypeError)):
        to_decimal(literal)


def test_plain_decimal_literals_are_accepted() -> None:
    assert to_decimal("65432.10") == Decimal("65432.10")
    assert to_decimal("-12.5") == Decimal("-12.5")
    assert to_decimal(7) == Decimal(7)
    assert to_decimal(Decimal("0.0001")) == Decimal("0.0001")


def test_money_rounds_half_up_at_eight_decimals() -> None:
    assert money("0.000000005") == Decimal("0.00000001")
    assert money("0.000000004") == Decimal("0.00000000")
    assert money("10000") == Decimal("10000.00000000")


def test_rate_uses_ten_decimals() -> None:
    assert rate("0.0002") == Decimal("0.0002000000")
    assert rate("0.00000000005") == Decimal("0.0000000001")


def test_quantities_never_round_up_to_grant_extra_size() -> None:
    step = Decimal("0.001")
    # 0.0019 is 1.9 steps: must floor to 0.001, never 0.002.
    assert round_down_to_step("0.0019", step) == Decimal("0.00100000")
    assert round_down_to_step("0.0009", step) == Decimal("0.00000000")
    assert round_down_to_step("1.23456789", step) == Decimal("1.23400000")


def test_step_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        round_down_to_step("1", Decimal("0"))


def test_prices_round_to_the_instrument_tick() -> None:
    assert round_to_tick("65432.14", Decimal("0.10")) == Decimal("65432.10000000")
    assert round_to_tick("65432.15", Decimal("0.10")) == Decimal("65432.20000000")


def test_plain_never_uses_scientific_notation_and_keeps_two_decimals() -> None:
    assert plain(Decimal("1E+3")) == "1000.00"
    assert plain(Decimal("1E-8")) == "0.00000001"
    assert plain(Decimal("10000.00000000")) == "10000.00"
    assert plain(Decimal("-12.5")) == "-12.50"
    assert "e" not in plain(Decimal("1E-8")).lower()


def test_utc_iso_is_millisecond_precision_with_z() -> None:
    moment = datetime(2026, 10, 30, 2, 8, 45, 123456, tzinfo=UTC)
    assert utc_iso(moment) == "2026-10-30T02:08:45.123Z"


def test_utc_iso_normalizes_offsets_to_utc() -> None:
    plus_three_thirty = timezone(timedelta(hours=3, minutes=30))
    moment = datetime(2026, 10, 30, 5, 38, 45, 0, tzinfo=plus_three_thirty)
    assert utc_iso(moment) == "2026-10-30T02:08:45.000Z"


def test_is_utc_detects_naive_and_offset_values() -> None:
    assert is_utc(datetime(2026, 1, 1, tzinfo=UTC))
    # Deliberately naive input: this is exactly what must be rejected.
    assert not is_utc(datetime(2026, 1, 1))
    assert not is_utc(datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=1))))


def test_value_objects_parse_through_the_policy() -> None:
    assert Money.parse("10").plain() == "10.00"
    assert Price.parse("65432.1").plain() == "65432.10"
    assert Quantity.parse("0.0019", Decimal("0.001")).plain() == "0.001"
    assert Rate.parse("0.0002").plain() == "0.0002"


def test_leverage_must_be_at_least_one() -> None:
    assert Leverage(1).value == 1
    with pytest.raises(ValidationError):
        Leverage(0)


def test_value_objects_are_frozen() -> None:
    price = Price.parse("1.00")
    with pytest.raises(Exception, match=r"cannot assign to field|frozen"):
        price.value = Decimal("2.00")  # type: ignore[misc]
