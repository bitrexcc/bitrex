"""Double-entry ledger invariants (``docs/ARCHITECTURE.md`` section 6).

Every assertion here is a financial invariant, not a mock interaction.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bitrex.domain.exceptions import ValidationError
from bitrex.domain.ledger import (
    LedgerEntry,
    Posting,
    assert_balanced,
    balances_by_account,
    balances_by_kind,
    build_transaction,
    compensating_entries,
    fold_balance,
)
from bitrex.domain.value_objects import Direction, LedgerAccountKind, LedgerEntryType

OCCURRED_AT = datetime(2026, 10, 30, 2, 7, 11, tzinfo=UTC)
USDT = "USDT"


def _posting(kind: LedgerAccountKind, direction: Direction, amount: str) -> Posting:
    return Posting(
        account_id=f"user-1:{kind.value}",
        account_kind=kind,
        direction=direction,
        amount=Decimal(amount),
        currency=USDT,
    )


def _opening_balance() -> tuple[LedgerEntry, ...]:
    return build_transaction(
        (
            _posting(LedgerAccountKind.WALLET, Direction.CREDIT, "10000.00"),
            _posting(LedgerAccountKind.FAUCET, Direction.DEBIT, "10000.00"),
        ),
        transaction_id="tx-1",
        entry_ids=("e-1", "e-2"),
        occurred_at=OCCURRED_AT,
        entry_type=LedgerEntryType.INITIAL_BALANCE,
        description="Initial virtual balance",
        reference_type="user",
        reference_id="user-1",
    )


def test_balanced_transaction_is_accepted_and_entries_are_immutable() -> None:
    entries = _opening_balance()
    assert len(entries) == 2
    assert_balanced(entries)
    assert entries[0].signed_amount == Decimal("10000.00000000")
    assert entries[1].signed_amount == Decimal("-10000.00000000")

    with pytest.raises(FrozenInstanceError):
        entries[0].amount = Decimal("1")  # type: ignore[misc]


def test_unbalanced_transaction_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Unbalanced"):
        build_transaction(
            (
                _posting(LedgerAccountKind.WALLET, Direction.CREDIT, "100.00"),
                _posting(LedgerAccountKind.FAUCET, Direction.DEBIT, "99.00"),
            ),
            transaction_id="tx-bad",
            entry_ids=("e-1", "e-2"),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.CORRECTION,
            description="broken",
        )


def test_a_transaction_needs_at_least_two_postings() -> None:
    with pytest.raises(ValidationError, match="at least two"):
        build_transaction(
            (_posting(LedgerAccountKind.WALLET, Direction.CREDIT, "1.00"),),
            transaction_id="tx-one",
            entry_ids=("e-1",),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.CORRECTION,
            description="one sided",
        )


def test_entry_ids_must_be_unique_and_complete() -> None:
    with pytest.raises(ValidationError, match="unique"):
        build_transaction(
            (
                _posting(LedgerAccountKind.WALLET, Direction.CREDIT, "1.00"),
                _posting(LedgerAccountKind.FAUCET, Direction.DEBIT, "1.00"),
            ),
            transaction_id="tx-dup",
            entry_ids=("e-1", "e-1"),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.CORRECTION,
            description="duplicate ids",
        )
    with pytest.raises(ValidationError, match="One entry id"):
        build_transaction(
            (
                _posting(LedgerAccountKind.WALLET, Direction.CREDIT, "1.00"),
                _posting(LedgerAccountKind.FAUCET, Direction.DEBIT, "1.00"),
            ),
            transaction_id="tx-short",
            entry_ids=("e-1",),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.CORRECTION,
            description="missing id",
        )


@pytest.mark.parametrize("amount", ["0", "-1.00"])
def test_amounts_must_be_strictly_positive(amount: str) -> None:
    with pytest.raises(ValidationError, match="strictly positive"):
        build_transaction(
            (
                _posting(LedgerAccountKind.WALLET, Direction.CREDIT, amount),
                _posting(LedgerAccountKind.FAUCET, Direction.DEBIT, "1.00"),
            ),
            transaction_id="tx-zero",
            entry_ids=("e-1", "e-2"),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.CORRECTION,
            description="non positive",
        )


def test_mixed_currencies_are_rejected() -> None:
    with pytest.raises(ValidationError, match="one currency"):
        build_transaction(
            (
                Posting("a", LedgerAccountKind.WALLET, Direction.CREDIT, Decimal("1"), "USDT"),
                Posting("b", LedgerAccountKind.FAUCET, Direction.DEBIT, Decimal("1"), "USD"),
            ),
            transaction_id="tx-mixed",
            entry_ids=("e-1", "e-2"),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.CORRECTION,
            description="mixed",
        )


def test_balance_is_derived_by_folding_entries() -> None:
    entries = list(_opening_balance())
    entries.extend(
        build_transaction(
            (
                _posting(LedgerAccountKind.AVAILABLE, Direction.DEBIT, "500.00"),
                _posting(LedgerAccountKind.RESERVED_MARGIN, Direction.CREDIT, "500.00"),
            ),
            transaction_id="tx-2",
            entry_ids=("e-3", "e-4"),
            occurred_at=OCCURRED_AT,
            entry_type=LedgerEntryType.MARGIN_RESERVED,
            description="Reserve margin",
        )
    )

    assert fold_balance(entries, "user-1:WALLET") == Decimal("10000.00000000")
    assert fold_balance(entries, "user-1:AVAILABLE") == Decimal("-500.00000000")
    assert fold_balance(entries, "user-1:RESERVED_MARGIN") == Decimal("500.00000000")
    assert fold_balance(entries, "user-1:UNKNOWN") == Decimal("0.00000000")

    by_kind = balances_by_kind(entries)
    assert by_kind[LedgerAccountKind.RESERVED_MARGIN] == Decimal("500.00000000")
    assert sum(by_kind.values()) == Decimal("0.00000000")


def test_balances_by_account_groups_correctly() -> None:
    balances = balances_by_account(_opening_balance())
    assert balances == {
        "user-1:WALLET": Decimal("10000.00000000"),
        "user-1:FAUCET": Decimal("-10000.00000000"),
    }


def test_compensating_entries_reverse_the_original_and_reference_it() -> None:
    original = _opening_balance()
    correction = compensating_entries(
        original,
        transaction_id="tx-1-reversal",
        entry_ids=("c-1", "c-2"),
        occurred_at=OCCURRED_AT,
        description="Correct a mistaken opening balance",
    )

    assert_balanced(correction)
    assert all(entry.entry_type is LedgerEntryType.CORRECTION for entry in correction)
    assert [entry.reverses_entry_id for entry in correction] == ["e-1", "e-2"]
    assert correction[0].direction is Direction.DEBIT
    assert correction[1].direction is Direction.CREDIT

    combined = [*original, *correction]
    assert fold_balance(combined, "user-1:WALLET") == Decimal("0.00000000")
    assert fold_balance(combined, "user-1:FAUCET") == Decimal("0.00000000")


def test_idempotency_key_is_preserved_on_every_entry() -> None:
    entries = build_transaction(
        (
            _posting(LedgerAccountKind.WALLET, Direction.CREDIT, "10.00"),
            _posting(LedgerAccountKind.FAUCET, Direction.DEBIT, "10.00"),
        ),
        transaction_id="tx-idem",
        entry_ids=("e-9", "e-10"),
        occurred_at=OCCURRED_AT,
        entry_type=LedgerEntryType.INITIAL_BALANCE,
        description="idempotent opening",
        idempotency_key="open:user-1",
    )
    assert {entry.idempotency_key for entry in entries} == {"open:user-1"}


def test_domain_has_no_balance_mutation_api() -> None:
    """A guard against the failure mode AGENTS.md section 4.5 forbids: no mutable balance."""
    public_names = {name for name in dir(LedgerEntry) if not name.startswith("_")}
    assert "balance" not in public_names
    assert "set_balance" not in public_names
    assert not any("update" in name for name in public_names)
