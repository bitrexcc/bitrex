"""Account and ledger wire schemas (``docs/API.md`` §7.3, §11)."""

from __future__ import annotations

from uuid import UUID

from bitrex.domain.accounts import AccountStatus
from bitrex.domain.ledger import AccountType, EntryType, LedgerReferenceType
from bitrex.domain.market import PriceSource
from bitrex.presentation.schemas.common import CamelModel, DecimalString, Timestamp


class AccountSchema(CamelModel):
    id: UUID
    user_id: UUID
    status: AccountStatus
    settlement_asset: str
    created_at: Timestamp


class BalanceSchema(CamelModel):
    settlement_asset: str
    collateral_balance: DecimalString
    reserved_margin: DecimalString
    unrealized_pnl: DecimalString
    equity: DecimalString
    free_margin: DecimalString
    realized_pnl_total: DecimalString
    as_of: Timestamp
    price_source: PriceSource


class LedgerEntrySchema(CamelModel):
    id: UUID
    transaction_id: UUID
    account_type: AccountType
    entry_type: EntryType
    amount: DecimalString
    asset: str
    reference_type: LedgerReferenceType | None
    reference_id: UUID | None
    description: str | None
    posted_at: Timestamp
