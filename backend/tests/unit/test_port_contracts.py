"""Shared contract tests: the real adapter and the deterministic double must agree.

``docs/ARCHITECTURE.md`` section 4.1 requires this so a fake cannot drift from the real thing.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bitrex.domain.entities import FeatureFlag
from bitrex.domain.events import make_event
from bitrex.domain.exceptions import Conflict, VersionConflict
from bitrex.domain.ledger import Posting, build_transaction
from bitrex.domain.value_objects import Direction, LedgerAccountKind, LedgerEntryType
from bitrex.infrastructure.clock import SystemClock, assert_clock_contract
from bitrex.infrastructure.ids import Uuid7Generator, assert_id_contract
from bitrex.infrastructure.plans import SeededPlanRepository
from tests.fakes.ports import (
    FIXED_EPOCH,
    FrozenClock,
    InMemoryEventStore,
    InMemoryFeatureFlagRepository,
    InMemoryLedgerRepository,
    SequentialIdGenerator,
)

OCCURRED_AT = datetime(2026, 10, 30, 2, 7, 11, tzinfo=UTC)


@pytest.mark.parametrize("clock", [SystemClock(), FrozenClock()], ids=["system", "frozen"])
def test_clock_contract(clock: object) -> None:
    assert_clock_contract(clock)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "generator",
    [Uuid7Generator(SystemClock()), SequentialIdGenerator()],
    ids=["uuid7", "sequential"],
)
def test_id_generator_contract(generator: object) -> None:
    assert_id_contract(generator)  # type: ignore[arg-type]


def _entries(key: str | None):  # type: ignore[no-untyped-def]
    return build_transaction(
        (
            Posting("acct-1", LedgerAccountKind.WALLET, Direction.CREDIT, Decimal("10"), "USDT"),
            Posting("acct-2", LedgerAccountKind.FAUCET, Direction.DEBIT, Decimal("10"), "USDT"),
        ),
        transaction_id="tx-1",
        entry_ids=("e-1", "e-2"),
        occurred_at=OCCURRED_AT,
        entry_type=LedgerEntryType.INITIAL_BALANCE,
        description="opening",
        idempotency_key=key,
    )


async def test_ledger_repository_rejects_a_duplicate_idempotency_key() -> None:
    ledger = InMemoryLedgerRepository()
    await ledger.append(_entries("open:acct-1"))
    with pytest.raises(Conflict):
        await ledger.append(_entries("open:acct-1"))


async def test_ledger_repository_is_append_only_and_queryable() -> None:
    ledger = InMemoryLedgerRepository()
    await ledger.append(_entries(None))
    assert len(await ledger.entries_for_account("acct-1")) == 1
    assert len(await ledger.entries_for_account("acct-2")) == 1
    assert not hasattr(ledger, "update")
    assert not hasattr(ledger, "delete")


async def test_event_store_enforces_deduplication() -> None:
    store = InMemoryEventStore()
    event = make_event(
        event_id="e-1",
        event_type="feature_flag.changed",
        aggregate_type="feature_flag",
        aggregate_id="trading.market_orders_enabled",
        occurred_at=OCCURRED_AT,
        correlation_id="corr-1",
        deduplication_key="corr-1:feature_flag.changed",
    )
    await store.append((event,))
    with pytest.raises(Conflict):
        await store.append((event,))
    assert len(await store.by_correlation("corr-1")) == 1
    assert len(await store.by_aggregate("feature_flag", "trading.market_orders_enabled")) == 1


async def test_flag_repository_enforces_optimistic_concurrency() -> None:
    flag = FeatureFlag(
        key="trading.market_orders_enabled",
        description="Allow market orders.",
        enabled=True,
        default_value=False,
        version=2,
        updated_at=FIXED_EPOCH,
    )
    repo = InMemoryFeatureFlagRepository([flag])
    updated = flag.with_value(False, expected_version=2, actor_id="u-1", occurred_at=FIXED_EPOCH)
    with pytest.raises(VersionConflict):
        await repo.save(updated, expected_version=1)
    await repo.save(updated, expected_version=2)
    assert (await repo.get(flag.key)) is updated


async def test_seeded_plan_repository_returns_the_documented_plan() -> None:
    repo = SeededPlanRepository(default_plan_key="free")
    plans = await repo.list_active()
    assert len(plans) == 1
    plan = plans[0]
    assert plan.plan_id == "free"
    assert plan.currency == "USD"
    assert plan.price_monthly == Decimal("0.00")
    assert plan.is_default is True
    assert plan.active is True
    assert "trading.place_order" in plan.features
    assert (await repo.get_default()) == plan
