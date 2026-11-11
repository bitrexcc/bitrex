"""Use-case behaviour with deterministic doubles.

Each test asserts business outcomes (balances, versions, events, audit rows), plus the two things
the rules make mandatory: the entitlement call happens, and state + audit + event are written inside
one unit of work.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bitrex.application.dto import RequestContext
from bitrex.application.use_cases.balance import BalanceQuery, GetDerivedBalance
from bitrex.application.use_cases.entitlements import ResolveEntitlements
from bitrex.application.use_cases.feature_flags import (
    FeatureGate,
    ListFeatureFlags,
    UpdateFeatureFlag,
    UpdateFeatureFlagCommand,
)
from bitrex.application.use_cases.plans import ListPlans
from bitrex.domain.entities import FeatureFlag, Plan, User
from bitrex.domain.exceptions import (
    AccountBlocked,
    EntitlementRequired,
    Forbidden,
    NotFound,
    ValidationError,
    VersionConflict,
)
from bitrex.domain.ledger import Posting, build_transaction
from bitrex.domain.value_objects import (
    KNOWN_FEATURES,
    AccountStatus,
    Direction,
    LedgerAccountKind,
    LedgerEntryType,
)
from tests.fakes.ports import (
    FrozenClock,
    InMemoryAdminActionRepository,
    InMemoryEventStore,
    InMemoryFeatureFlagRepository,
    InMemoryLedgerRepository,
    InMemoryPlanRepository,
    InMemoryUserRepository,
    RecordingEntitlementService,
    RecordingUnitOfWork,
    SequentialIdGenerator,
)

OCCURRED_AT = datetime(2026, 10, 30, 2, 7, 11, tzinfo=UTC)
USER_ID = "u-1"


def _user(*, role: str = "user", status: AccountStatus = AccountStatus.ACTIVE) -> User:
    return User(
        user_id=USER_ID,
        email="person@example.com",
        status=status,
        roles=frozenset({role}),
        created_at=OCCURRED_AT,
        display_name=None,
    )


def _flag(*, version: int = 3, enabled: bool = True) -> FeatureFlag:
    return FeatureFlag(
        key="trading.market_orders_enabled",
        description="Allow market orders.",
        enabled=enabled,
        default_value=False,
        version=version,
        updated_at=OCCURRED_AT,
        updated_by=None,
    )


def _posting(kind: LedgerAccountKind, direction: Direction, amount: str) -> Posting:
    return Posting(
        account_id=f"{USER_ID}:{kind.value}",
        account_kind=kind,
        direction=direction,
        amount=Decimal(amount),
        currency="USDT",
    )


async def _funded_ledger() -> InMemoryLedgerRepository:
    ledger = InMemoryLedgerRepository()
    await ledger.append(
        build_transaction(
            (
                _posting(LedgerAccountKind.WALLET, Direction.CREDIT, "10000.00"),
                _posting(LedgerAccountKind.FAUCET, Direction.DEBIT, "10000.00"),
            ),
            transaction_id="tx-1",
            entry_ids=("e-1", "e-2"),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.INITIAL_BALANCE,
            description="Initial virtual balance",
        )
    )
    await ledger.append(
        build_transaction(
            (
                _posting(LedgerAccountKind.AVAILABLE, Direction.CREDIT, "10000.00"),
                _posting(LedgerAccountKind.FAUCET, Direction.DEBIT, "10000.00"),
            ),
            transaction_id="tx-2",
            entry_ids=("e-3", "e-4"),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.INITIAL_BALANCE,
            description="Credit spendable balance",
        )
    )
    await ledger.append(
        build_transaction(
            (
                _posting(LedgerAccountKind.RESERVED_MARGIN, Direction.CREDIT, "500.00"),
                _posting(LedgerAccountKind.AVAILABLE, Direction.DEBIT, "500.00"),
            ),
            transaction_id="tx-3",
            entry_ids=("e-5", "e-6"),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.MARGIN_RESERVED,
            description="Reserve margin",
        )
    )
    return ledger


# --------------------------------------------------------------------------- balance


async def test_derived_balance_folds_the_ledger() -> None:
    use_case = GetDerivedBalance(
        users=InMemoryUserRepository([_user()]),
        ledger=await _funded_ledger(),
        clock=FrozenClock(),
    )
    view = await use_case.execute(BalanceQuery(user_id=USER_ID))

    assert view.wallet == Decimal("10000.00000000")
    assert view.available == Decimal("9500.00000000")
    assert view.reserved_margin == Decimal("500.00000000")
    assert {line.kind for line in view.accounts} == {"AVAILABLE", "RESERVED_MARGIN"}


async def test_balance_rejects_a_blocked_account() -> None:
    use_case = GetDerivedBalance(
        users=InMemoryUserRepository([_user(status=AccountStatus.BLOCKED)]),
        ledger=await _funded_ledger(),
        clock=FrozenClock(),
    )
    with pytest.raises(AccountBlocked):
        await use_case.execute(BalanceQuery(user_id=USER_ID))


async def test_balance_rejects_an_unknown_account() -> None:
    use_case = GetDerivedBalance(
        users=InMemoryUserRepository([]),
        ledger=await _funded_ledger(),
        clock=FrozenClock(),
    )
    with pytest.raises(NotFound):
        await use_case.execute(BalanceQuery(user_id=USER_ID))


# --------------------------------------------------------------------------- entitlements


async def test_entitlement_port_is_called_for_every_known_feature() -> None:
    entitlements = RecordingEntitlementService()
    use_case = ResolveEntitlements(
        users=InMemoryUserRepository([_user()]),
        entitlements=entitlements,
        clock=FrozenClock(),
        default_plan_key="free",
    )
    result = await use_case.execute(USER_ID)

    assert [call[1] for call in entitlements.calls] == list(KNOWN_FEATURES)
    assert result.plan_id == "free"
    assert result.account_status == "active"
    assert all(decision.allowed for decision in result.entitlements)


async def test_entitlements_reject_a_blocked_account_before_asking_the_plan() -> None:
    entitlements = RecordingEntitlementService()
    use_case = ResolveEntitlements(
        users=InMemoryUserRepository([_user(status=AccountStatus.BLOCKED)]),
        entitlements=entitlements,
        clock=FrozenClock(),
        default_plan_key="free",
    )
    with pytest.raises(AccountBlocked):
        await use_case.execute(USER_ID)
    assert entitlements.calls == []


# --------------------------------------------------------------------------- feature flags


def _update_use_case(
    *,
    user: User,
    flags: InMemoryFeatureFlagRepository,
    entitlements: RecordingEntitlementService | None = None,
) -> tuple[
    UpdateFeatureFlag,
    RecordingEntitlementService,
    InMemoryEventStore,
    InMemoryAdminActionRepository,
    RecordingUnitOfWork,
]:
    entitlements = entitlements or RecordingEntitlementService()
    events = InMemoryEventStore()
    actions = InMemoryAdminActionRepository()
    uow = RecordingUnitOfWork()
    use_case = UpdateFeatureFlag(
        users=InMemoryUserRepository([user]),
        entitlements=entitlements,
        flags=flags,
        events=events,
        admin_actions=actions,
        unit_of_work=uow,
        clock=FrozenClock(),
        ids=SequentialIdGenerator(),
    )
    return use_case, entitlements, events, actions, uow


def _command(**overrides: object) -> UpdateFeatureFlagCommand:
    values: dict[str, object] = {
        "key": "trading.market_orders_enabled",
        "enabled": False,
        "reason": "Disabling market orders during incident INC-42",
        "expected_version": 3,
        "context": RequestContext(
            correlation_id="corr-1",
            actor_id=USER_ID,
            actor_email="admin@example.com",
        ),
    }
    values.update(overrides)
    return UpdateFeatureFlagCommand(**values)  # type: ignore[arg-type]


async def test_flag_update_writes_state_audit_and_event_in_one_transaction() -> None:
    flags = InMemoryFeatureFlagRepository([_flag(version=3)])
    use_case, entitlements, events, actions, uow = _update_use_case(
        user=_user(role="admin"), flags=flags
    )

    result = await use_case.execute(_command())

    assert result.flag.enabled is False
    assert result.flag.version == 4
    assert entitlements.calls == [(USER_ID, "admin.access")]
    assert uow.calls == ["begin", "commit"]

    assert len(actions.actions) == 1
    assert actions.actions[0].action == "feature_flag.changed"
    assert actions.actions[0].reason.startswith("Disabling market orders")
    assert actions.actions[0].correlation_id == "corr-1"

    assert len(events.events) == 1
    event = events.events[0]
    assert event.event_type == "feature_flag.changed"
    assert event.payload is not None
    assert event.payload["oldEnabled"] is True
    assert event.payload["newEnabled"] is False
    assert event.payload["version"] == 4
    assert event.deduplication_key == "corr-1:feature_flag.changed"


async def test_non_admin_is_forbidden_before_any_entitlement_call() -> None:
    flags = InMemoryFeatureFlagRepository([_flag()])
    use_case, entitlements, events, actions, uow = _update_use_case(
        user=_user(role="user"), flags=flags
    )

    with pytest.raises(Forbidden):
        await use_case.execute(_command())

    assert entitlements.calls == []
    assert uow.calls == []
    assert actions.actions == []
    assert events.events == []


async def test_denied_entitlement_blocks_the_change() -> None:
    flags = InMemoryFeatureFlagRepository([_flag()])
    denied = RecordingEntitlementService(allow=False, reason="plan does not include admin")
    use_case, _, events, actions, uow = _update_use_case(
        user=_user(role="admin"), flags=flags, entitlements=denied
    )

    with pytest.raises(EntitlementRequired):
        await use_case.execute(_command())

    assert uow.calls == []
    assert actions.actions == []
    assert events.events == []


async def test_blocked_admin_cannot_change_a_flag() -> None:
    flags = InMemoryFeatureFlagRepository([_flag()])
    use_case, entitlements, _, _, _ = _update_use_case(
        user=_user(role="admin", status=AccountStatus.BLOCKED), flags=flags
    )

    with pytest.raises(AccountBlocked):
        await use_case.execute(_command())

    # Entitlement is evaluated before status, and a positive decision never overrides "blocked".
    assert entitlements.calls == [(USER_ID, "admin.access")]


async def test_stale_version_is_rejected_and_nothing_is_written() -> None:
    flags = InMemoryFeatureFlagRepository([_flag(version=3)])
    use_case, _, events, actions, uow = _update_use_case(user=_user(role="admin"), flags=flags)

    with pytest.raises(VersionConflict):
        await use_case.execute(_command(expected_version=2))

    assert uow.calls == []
    assert flags.saved == []
    assert actions.actions == []
    assert events.events == []


@pytest.mark.parametrize("reason", ["", "abcd", "x" * 501])
async def test_reason_length_is_enforced(reason: str) -> None:
    flags = InMemoryFeatureFlagRepository([_flag()])
    use_case, _, _, _, _ = _update_use_case(user=_user(role="admin"), flags=flags)

    with pytest.raises(ValidationError):
        await use_case.execute(_command(reason=reason))


async def test_unknown_flag_is_not_found() -> None:
    flags = InMemoryFeatureFlagRepository([])
    use_case, _, _, _, _ = _update_use_case(user=_user(role="admin"), flags=flags)

    with pytest.raises(NotFound):
        await use_case.execute(_command())


async def test_list_flags_paginates() -> None:
    flags = InMemoryFeatureFlagRepository(
        [
            _flag(),
            FeatureFlag(
                key="trading.limit_orders_enabled",
                description="x",
                enabled=False,
                default_value=False,
                version=1,
                updated_at=OCCURRED_AT,
            ),
            FeatureFlag(
                key="trading.liquidation_enabled",
                description="y",
                enabled=True,
                default_value=False,
                version=1,
                updated_at=OCCURRED_AT,
            ),
        ]
    )
    page = await ListFeatureFlags(flags=flags).execute(page=1, page_size=2)
    assert len(page.items) == 2
    assert page.total == 3
    assert page.has_next is True


class _BrokenFlagRepository:
    async def get(self, key: str) -> FeatureFlag | None:
        raise RuntimeError("flag store unavailable")

    async def list(self) -> tuple[FeatureFlag, ...]:
        return ()

    async def save(self, flag: FeatureFlag, *, expected_version: int) -> None:
        raise RuntimeError("flag store unavailable")


async def test_feature_gate_fails_closed_when_the_store_breaks() -> None:
    gate = FeatureGate(flags=_BrokenFlagRepository())
    assert await gate.is_enabled("trading.market_orders_enabled") is False


async def test_feature_gate_uses_the_safe_default_for_an_unknown_flag() -> None:
    gate = FeatureGate(flags=InMemoryFeatureFlagRepository([]))
    assert await gate.is_enabled("trading.market_orders_enabled") is False
    assert await gate.is_enabled("trading.market_orders_enabled", default=True) is True


# --------------------------------------------------------------------------- plans


async def test_list_plans_returns_active_plans_only() -> None:
    plans = InMemoryPlanRepository(
        [
            Plan(
                "free",
                "Free",
                "All currently implemented features.",
                Decimal("0.00"),
                "USD",
                KNOWN_FEATURES,
                True,
                True,
            ),
            Plan("retired", "Retired", "old", Decimal("1.00"), "USD", (), False, False),
        ]
    )
    result = await ListPlans(plans=plans).execute()
    assert [plan.plan_id for plan in result] == ["free"]
