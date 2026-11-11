"""Event envelope contract (``docs/ARCHITECTURE.md`` section 5.2, AGENTS.md section 5)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from bitrex.domain.events import EVENT_TYPES, make_event
from bitrex.domain.exceptions import ValidationError

OCCURRED_AT = datetime(2026, 10, 30, 2, 8, 45, 123000, tzinfo=UTC)


def _event(**overrides: object):  # type: ignore[no-untyped-def]
    kwargs: dict[str, object] = {
        "event_id": "e-1",
        "event_type": "feature_flag.changed",
        "aggregate_type": "feature_flag",
        "aggregate_id": "trading.market_orders_enabled",
        "occurred_at": OCCURRED_AT,
        "correlation_id": "corr-1",
    }
    kwargs.update(overrides)
    return make_event(**kwargs)  # type: ignore[arg-type]


def test_documented_event_is_accepted() -> None:
    event = _event(payload={"key": "trading.market_orders_enabled"})
    assert event.event_version == 1
    assert event.payload == {"key": "trading.market_orders_enabled"}
    assert event.causation_id is None
    assert event.user_id is None


def test_undocumented_event_type_is_rejected() -> None:
    with pytest.raises(ValidationError, match="event type"):
        _event(event_type="order.exploded")


def test_undocumented_aggregate_type_is_rejected() -> None:
    with pytest.raises(ValidationError, match="aggregate type"):
        _event(aggregate_type="spaceship")


def test_event_version_starts_at_one() -> None:
    with pytest.raises(ValidationError):
        _event(event_version=0)


def test_occurred_at_must_be_timezone_aware_utc() -> None:
    with pytest.raises(ValidationError, match="UTC"):
        _event(occurred_at=datetime(2026, 10, 30, 2, 8, 45))
    with pytest.raises(ValidationError, match="UTC"):
        _event(occurred_at=OCCURRED_AT.astimezone(timezone(timedelta(hours=2))))


def test_correlation_id_is_required_for_tracing() -> None:
    with pytest.raises(ValidationError, match="correlation_id"):
        _event(correlation_id="")


def test_payload_is_defensively_copied() -> None:
    source = {"key": "trading.market_orders_enabled"}
    event = _event(payload=source)
    source["key"] = "mutated"
    assert event.payload == {"key": "trading.market_orders_enabled"}


def test_no_persistence_fields_leak_into_the_domain_event() -> None:
    """``recorded_at`` and ``sequence`` belong to the store, not the business fact."""
    fields = (
        set(_event().__dict__)
        if hasattr(_event(), "__dict__")
        else set(
            _event().__slots__  # type: ignore[attr-defined]
        )
    )
    assert "recorded_at" not in fields
    assert "sequence" not in fields


def test_catalogue_contains_the_documented_event_types() -> None:
    expected = {
        "user.registered",
        "order.filled",
        "position.liquidated",
        "fee.charged",
        "feature_flag.changed",
        "admin.action_recorded",
    }
    assert expected <= EVENT_TYPES
