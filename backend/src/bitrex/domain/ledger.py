"""Append-only, double-entry ledger primitives.

Source of truth for money (``docs/ARCHITECTURE.md`` section 6, ``docs/DATABASE.md`` section 4).

This module is pure: it constructs and folds immutable entry records. It never reads a clock,
generates an identifier, or touches a database. Callers supply every id and every timestamp, which
is why ``build_transaction`` takes ``entry_ids`` and ``occurred_at`` explicitly.

Invariants enforced here:

* Every amount is a positive, 8-decimal ``Decimal`` (direction carries the sign).
* A transaction has at least two postings and ``sum(debits) == sum(credits)``.
* All postings in a transaction share one currency.
* Balances are derived by folding entries; there is no mutable balance.
* A correction is a NEW, balanced transaction whose entries reverse the originals and carry
  ``reverses_entry_id``. No entry is ever mutated.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final

from bitrex.domain.exceptions import ValidationError
from bitrex.domain.value_objects import (
    ZERO,
    Direction,
    LedgerAccountKind,
    LedgerEntryType,
    money,
)

CREDIT_SIGN: Final[Mapping[Direction, int]] = {
    Direction.CREDIT: 1,
    Direction.DEBIT: -1,
}


@dataclass(frozen=True, slots=True)
class Posting:
    """One side of a double-entry transaction, before it becomes a stored entry."""

    account_id: str
    account_kind: LedgerAccountKind
    direction: Direction
    amount: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    """An immutable, posted ledger entry. Never updated or deleted."""

    entry_id: str
    transaction_id: str
    account_id: str
    account_kind: LedgerAccountKind
    direction: Direction
    amount: Decimal
    currency: str
    entry_type: LedgerEntryType
    occurred_at: datetime
    description: str
    reference_type: str | None = None
    reference_id: str | None = None
    reverses_entry_id: str | None = None
    idempotency_key: str | None = None

    @property
    def signed_amount(self) -> Decimal:
        """Credit increases a normal-balance account, debit decreases it."""
        return self.amount * CREDIT_SIGN[self.direction]


def _validate_amount(amount: object, *, field: str) -> Decimal:
    quantized = money(amount)
    if quantized <= ZERO:
        raise ValidationError(
            "Ledger amount must be strictly positive.",
            details=[{"field": field, "issue": "not_positive"}],
        )
    return quantized


def assert_balanced(entries: Iterable[LedgerEntry]) -> None:
    """Raise ``ValidationError`` unless the postings in one transaction balance exactly."""
    total = ZERO
    count = 0
    for entry in entries:
        count += 1
        total += entry.signed_amount
    if count < 2:
        raise ValidationError(
            "A ledger transaction needs at least two postings.",
            details=[{"field": "postings", "issue": "too_few"}],
        )
    if total != ZERO:
        raise ValidationError(
            "Unbalanced ledger transaction.",
            details=[{"field": "postings", "issue": "debits_not_equal_credits"}],
        )


def build_transaction(
    postings: Sequence[Posting],
    *,
    transaction_id: str,
    entry_ids: Sequence[str],
    occurred_at: datetime,
    entry_type: LedgerEntryType,
    description: str,
    reference_type: str | None = None,
    reference_id: str | None = None,
    idempotency_key: str | None = None,
    reverses_entry_ids: Sequence[str | None] | None = None,
) -> tuple[LedgerEntry, ...]:
    """Build a balanced, append-only transaction.

    ``entry_ids`` come from the caller's id generator (Infrastructure). Keeping the construction
    pure means every financial invariant is testable with no database, clock, or network.
    """
    if len(postings) != len(entry_ids):
        raise ValidationError(
            "One entry id is required per posting.",
            details=[{"field": "entry_ids", "issue": "length_mismatch"}],
        )
    if len(set(entry_ids)) != len(entry_ids):
        raise ValidationError(
            "Entry ids must be unique.",
            details=[{"field": "entry_ids", "issue": "duplicate"}],
        )
    if reverses_entry_ids is not None and len(reverses_entry_ids) != len(postings):
        raise ValidationError(
            "One reversal reference is required per posting.",
            details=[{"field": "reverses_entry_ids", "issue": "length_mismatch"}],
        )
    if not transaction_id:
        raise ValidationError("transaction_id is required.")
    if not description:
        raise ValidationError("A ledger description is required.")

    currencies = {posting.currency for posting in postings}
    if len(currencies) != 1:
        raise ValidationError(
            "All postings in a transaction must share one currency.",
            details=[{"field": "currency", "issue": "mixed"}],
        )

    entries = tuple(
        LedgerEntry(
            entry_id=entry_id,
            transaction_id=transaction_id,
            account_id=posting.account_id,
            account_kind=posting.account_kind,
            direction=posting.direction,
            amount=_validate_amount(posting.amount, field=f"postings[{index}].amount"),
            currency=posting.currency,
            entry_type=entry_type,
            occurred_at=occurred_at,
            description=description,
            reference_type=reference_type,
            reference_id=reference_id,
            reverses_entry_id=(
                reverses_entry_ids[index] if reverses_entry_ids is not None else None
            ),
            idempotency_key=idempotency_key,
        )
        for index, (posting, entry_id) in enumerate(zip(postings, entry_ids, strict=True))
    )
    assert_balanced(entries)
    return entries


def compensating_entries(
    original: Sequence[LedgerEntry],
    *,
    transaction_id: str,
    entry_ids: Sequence[str],
    occurred_at: datetime,
    description: str,
    idempotency_key: str | None = None,
) -> tuple[LedgerEntry, ...]:
    """Reverse a posted transaction by appending new entries.

    ``docs/AGENTS.md`` section 4.6: posted entries are immutable. The reversed postings are
    balanced because the original transaction was balanced. ``reverses_entry_id`` preserves the
    audit link to the entry being corrected.
    """
    if not original:
        raise ValidationError("Nothing to correct.")
    assert_balanced(original)
    reversed_postings = tuple(
        Posting(
            account_id=entry.account_id,
            account_kind=entry.account_kind,
            direction=(
                Direction.DEBIT if entry.direction is Direction.CREDIT else Direction.CREDIT
            ),
            amount=entry.amount,
            currency=entry.currency,
        )
        for entry in original
    )
    return build_transaction(
        reversed_postings,
        transaction_id=transaction_id,
        entry_ids=entry_ids,
        occurred_at=occurred_at,
        entry_type=LedgerEntryType.CORRECTION,
        description=description,
        reference_type="ledger_entry",
        reference_id=original[0].transaction_id,
        idempotency_key=idempotency_key,
        reverses_entry_ids=tuple(entry.entry_id for entry in original),
    )


def fold_balance(entries: Iterable[LedgerEntry], account_id: str) -> Decimal:
    """The only way to obtain a balance: fold append-only entries."""
    return money(
        sum(
            (entry.signed_amount for entry in entries if entry.account_id == account_id),
            start=ZERO,
        )
    )


def balances_by_account(entries: Iterable[LedgerEntry]) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = {}
    for entry in entries:
        totals[entry.account_id] = totals.get(entry.account_id, ZERO) + entry.signed_amount
    return {account_id: money(value) for account_id, value in totals.items()}


def balances_by_kind(entries: Iterable[LedgerEntry]) -> dict[LedgerAccountKind, Decimal]:
    totals: dict[LedgerAccountKind, Decimal] = {}
    for entry in entries:
        totals[entry.account_kind] = totals.get(entry.account_kind, ZERO) + entry.signed_amount
    return {kind: money(value) for kind, value in totals.items()}
