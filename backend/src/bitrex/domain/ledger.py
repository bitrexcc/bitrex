"""Ledger vocabulary and the zero-sum invariant.

The ledger is the accounting source of truth: balances are projections, posted entries are immutable,
and every transaction is a balanced set of signed legs summing to exactly zero for its asset.

Unrealized PnL is **never** a ledger entry; it is added once, in the equity computation, from
position state (``docs/ARCHITECTURE.md`` §6).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from bitrex.domain.errors import InternalError


class AccountOwner(StrEnum):
    USER = "USER"
    SYSTEM = "SYSTEM"


class AccountType(StrEnum):
    """User accounts exposed on the wire, plus the system contra-accounts."""

    COLLATERAL = "COLLATERAL"
    RESERVED_MARGIN = "RESERVED_MARGIN"
    REALIZED_PNL = "REALIZED_PNL"

    VIRTUAL_MINT = "SYSTEM:VIRTUAL_MINT"
    FEE_POOL = "SYSTEM:FEE_POOL"
    INSURANCE_FUND = "SYSTEM:INSURANCE_FUND"
    FUNDING_CLEARING = "SYSTEM:FUNDING_CLEARING"

    @property
    def is_user_account(self) -> bool:
        return self in {
            AccountType.COLLATERAL,
            AccountType.RESERVED_MARGIN,
            AccountType.REALIZED_PNL,
        }


class EntryType(StrEnum):
    """Wire enum from ``docs/API.md`` §7.3 (mirrored in ``ledger_entries.entry_type``)."""

    INITIAL_GRANT = "INITIAL_GRANT"
    MARGIN_RESERVE = "MARGIN_RESERVE"
    MARGIN_RELEASE = "MARGIN_RELEASE"
    REALIZED_PNL = "REALIZED_PNL"
    FEE = "FEE"
    FUNDING = "FUNDING"
    LIQUIDATION_ADJUSTMENT = "LIQUIDATION_ADJUSTMENT"
    CORRECTION = "CORRECTION"


class LedgerReferenceType(StrEnum):
    ORDER = "ORDER"
    TRADE = "TRADE"
    POSITION = "POSITION"
    FUNDING_ROUND = "FUNDING_ROUND"
    ADMIN_ADJUSTMENT = "ADMIN_ADJUSTMENT"


class TransactionType(StrEnum):
    INITIAL_GRANT = "INITIAL_GRANT"
    MARGIN_RESERVE = "MARGIN_RESERVE"
    MARGIN_RELEASE = "MARGIN_RELEASE"
    REALIZED_PNL = "REALIZED_PNL"
    FEE = "FEE"
    FUNDING = "FUNDING"
    LIQUIDATION = "LIQUIDATION"
    CORRECTION = "CORRECTION"
    ADMIN_ADJUSTMENT = "ADMIN_ADJUSTMENT"


@dataclass(frozen=True, slots=True)
class LedgerLeg:
    """One signed posting. A positive amount credits the account, a negative amount debits it."""

    account_type: AccountType
    amount: Decimal
    owner_user_id: UUID | None

    def __post_init__(self) -> None:
        if self.amount == 0:
            raise InternalError("A ledger leg may not be zero.")
        if self.account_type.is_user_account and self.owner_user_id is None:
            raise InternalError("A user ledger account requires an owner.")
        if not self.account_type.is_user_account and self.owner_user_id is not None:
            raise InternalError("A system ledger account must not have a user owner.")


@dataclass(frozen=True, slots=True)
class PlannedTransaction:
    """A balanced posting set, validated before it reaches persistence."""

    transaction_type: TransactionType
    asset: str
    occurred_at: datetime
    legs: tuple[LedgerLeg, ...]
    entry_type: EntryType
    reference_type: LedgerReferenceType | None = None
    reference_id: UUID | None = None
    description: str | None = None
    correlation_id: UUID | None = None
    idempotency_key: str | None = None

    def __post_init__(self) -> None:
        if not self.legs:
            raise InternalError("A ledger transaction requires at least two legs.")
        total = sum((leg.amount for leg in self.legs), Decimal(0))
        if total != 0:
            raise InternalError(
                f"Ledger transaction does not balance: {self.transaction_type.value} sums to {total}."
            )


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    """A posted, immutable entry as read back from the ledger."""

    id: UUID
    transaction_id: UUID
    account_type: AccountType
    entry_type: EntryType
    amount: Decimal
    asset: str
    reference_type: LedgerReferenceType | None
    reference_id: UUID | None
    description: str | None
    posted_at: datetime


@dataclass(frozen=True, slots=True)
class Balances:
    """Balances derived from the ledger. ``unrealized_pnl`` is added by the caller."""

    settlement_asset: str
    collateral: Decimal
    reserved_margin: Decimal
    realized_pnl: Decimal

    @property
    def collateral_total(self) -> Decimal:
        return self.collateral + self.reserved_margin
