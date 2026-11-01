"""Append-only ledger persistence.

The repository exposes no update or delete path for entries. Posting a transaction inserts its
balanced legs and updates the ``ledger_balances`` projection in the same database transaction; the
projection row is locked (``SELECT … FOR UPDATE``) in a deterministic account order to avoid deadlocks
and lost updates. A deferred constraint trigger in the initial migration additionally proves that
every transaction sums to zero.

``unrealized_pnl`` is never written here; equity is computed at read time.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from bitrex.application.ports.repositories import LedgerFilter, SortKey
from bitrex.domain.ledger import (
    AccountOwner,
    AccountType,
    Balances,
    EntryType,
    LedgerEntry,
    LedgerReferenceType,
    PlannedTransaction,
)
from bitrex.infrastructure.database.models import (
    LedgerAccountModel,
    LedgerBalanceModel,
    LedgerEntryModel,
    LedgerTransactionModel,
)


class SqlAlchemyLedgerRepository:
    def __init__(self, session: Session, *, clock_now: datetime) -> None:
        self._session = session
        self._now = clock_now

    # --- accounts --------------------------------------------------------------------------

    def ensure_account(
        self,
        *,
        owner: AccountOwner,
        account_type: AccountType,
        asset: str,
        user_id: UUID | None = None,
    ) -> UUID:
        statement = select(LedgerAccountModel).where(
            LedgerAccountModel.owner_type == owner.value,
            LedgerAccountModel.account_type == account_type.value,
            LedgerAccountModel.asset == asset,
        )
        statement = (
            statement.where(LedgerAccountModel.user_id.is_(None))
            if user_id is None
            else statement.where(LedgerAccountModel.user_id == user_id)
        )
        existing = self._session.scalar(statement)
        if existing is not None:
            return existing.id

        account_id = uuid4()
        self._session.add(
            LedgerAccountModel(
                id=account_id,
                owner_type=owner.value,
                user_id=user_id,
                account_type=account_type.value,
                asset=asset,
                label=None,
                created_at=self._now,
                is_active=True,
            )
        )
        self._session.flush()
        return account_id

    def user_account_ids(self, user_id: UUID) -> dict[AccountType, UUID]:
        rows = self._session.execute(
            select(LedgerAccountModel.account_type, LedgerAccountModel.id).where(
                LedgerAccountModel.user_id == user_id,
                LedgerAccountModel.owner_type == AccountOwner.USER.value,
            )
        ).all()
        return {AccountType(account_type): account_id for account_type, account_id in rows}

    # --- posting ---------------------------------------------------------------------------

    def append(self, transaction: PlannedTransaction) -> UUID:
        if transaction.idempotency_key is not None:
            existing = self._session.scalar(
                select(LedgerTransactionModel).where(
                    LedgerTransactionModel.idempotency_key == transaction.idempotency_key
                )
            )
            if existing is not None:
                return existing.id

        transaction_id = uuid4()
        transaction_row = LedgerTransactionModel(
            id=transaction_id,
            transaction_type=transaction.transaction_type.value,
            asset=transaction.asset,
            reference_type=(
                transaction.reference_type.value if transaction.reference_type else None
            ),
            reference_id=transaction.reference_id,
            description=transaction.description,
            occurred_at=transaction.occurred_at,
            created_at=self._now,
            correlation_id=transaction.correlation_id,
            idempotency_key=transaction.idempotency_key,
        )
        self._session.add(transaction_row)
        # The transaction is the parent of every entry and the models carry no ORM relationship, so
        # flush it explicitly rather than relying on mapper ordering within a single flush.
        self._session.flush()

        # Resolve every account first, then lock the projection rows in a deterministic order.
        resolved: list[tuple[UUID, Decimal]] = []
        for leg in transaction.legs:
            owner = (
                AccountOwner.SYSTEM
                if leg.account_type.value.startswith("SYSTEM:")
                else AccountOwner.USER
            )
            account_id = self.ensure_account(
                owner=owner,
                account_type=leg.account_type,
                asset=transaction.asset,
                user_id=leg.owner_user_id,
            )
            resolved.append((account_id, leg.amount))

        for account_id, amount in resolved:
            self._session.add(
                LedgerEntryModel(
                    id=uuid4(),
                    transaction_id=transaction_id,
                    account_id=account_id,
                    entry_type=transaction.entry_type.value,
                    amount=amount,
                    asset=transaction.asset,
                    reference_type=(
                        transaction.reference_type.value if transaction.reference_type else None
                    ),
                    reference_id=transaction.reference_id,
                    posted_at=transaction.occurred_at,
                    created_at=self._now,
                )
            )

        for account_id, amount in sorted(resolved, key=lambda item: str(item[0])):
            balance = self._session.scalar(
                select(LedgerBalanceModel)
                .where(LedgerBalanceModel.account_id == account_id)
                .with_for_update()
            )
            if balance is None:
                self._session.add(
                    LedgerBalanceModel(
                        account_id=account_id,
                        balance=amount,
                        entry_count=1,
                        last_entry_id=None,
                        updated_at=self._now,
                    )
                )
            else:
                balance.balance = balance.balance + amount
                balance.entry_count = balance.entry_count + 1
                balance.updated_at = self._now

        self._session.flush()
        return transaction_id

    # --- reads -----------------------------------------------------------------------------

    def balances(self, user_id: UUID, asset: str) -> Balances:
        rows = self._session.execute(
            select(LedgerAccountModel.account_type, LedgerBalanceModel.balance)
            .join(
                LedgerBalanceModel,
                LedgerBalanceModel.account_id == LedgerAccountModel.id,
                isouter=True,
            )
            .where(
                LedgerAccountModel.user_id == user_id,
                LedgerAccountModel.asset == asset,
                LedgerAccountModel.owner_type == AccountOwner.USER.value,
            )
        ).all()

        totals = {
            account_type: (balance if balance is not None else Decimal(0))
            for account_type, balance in rows
        }
        return Balances(
            settlement_asset=asset,
            collateral=totals.get(AccountType.COLLATERAL.value, Decimal(0)),
            reserved_margin=totals.get(AccountType.RESERVED_MARGIN.value, Decimal(0)),
            realized_pnl=totals.get(AccountType.REALIZED_PNL.value, Decimal(0)),
        )

    def totals(self, user_id: UUID, account_type: AccountType) -> Decimal:
        value = self._session.scalar(
            select(LedgerBalanceModel.balance)
            .join(
                LedgerAccountModel,
                LedgerAccountModel.id == LedgerBalanceModel.account_id,
            )
            .where(
                LedgerAccountModel.user_id == user_id,
                LedgerAccountModel.account_type == account_type.value,
            )
        )
        return value or Decimal(0)

    def list_entries(
        self, filters: LedgerFilter, *, after: SortKey | None, limit: int
    ) -> list[LedgerEntry]:
        statement = (
            select(
                LedgerEntryModel.id,
                LedgerEntryModel.transaction_id,
                LedgerAccountModel.account_type,
                LedgerEntryModel.entry_type,
                LedgerEntryModel.amount,
                LedgerEntryModel.asset,
                LedgerEntryModel.reference_type,
                LedgerEntryModel.reference_id,
                LedgerTransactionModel.description,
                LedgerEntryModel.posted_at,
            )
            .join(LedgerAccountModel, LedgerAccountModel.id == LedgerEntryModel.account_id)
            .join(
                LedgerTransactionModel,
                LedgerTransactionModel.id == LedgerEntryModel.transaction_id,
            )
            .where(LedgerAccountModel.user_id == filters.user_id)
        )

        if filters.entry_types:
            statement = statement.where(
                LedgerEntryModel.entry_type.in_([entry.value for entry in filters.entry_types])
            )
        if filters.reference_type is not None:
            statement = statement.where(
                LedgerEntryModel.reference_type == filters.reference_type.value
            )
        if filters.posted_from is not None:
            statement = statement.where(LedgerEntryModel.posted_at >= filters.posted_from)
        if filters.posted_to is not None:
            statement = statement.where(LedgerEntryModel.posted_at < filters.posted_to)
        if after is not None:
            statement = statement.where(
                or_(
                    LedgerEntryModel.posted_at < after[0],
                    and_(
                        LedgerEntryModel.posted_at == after[0],
                        LedgerEntryModel.id < after[1],
                    ),
                )
            )

        statement = statement.order_by(
            LedgerEntryModel.posted_at.desc(), LedgerEntryModel.id.desc()
        ).limit(limit)

        return [
            LedgerEntry(
                id=row.id,
                transaction_id=row.transaction_id,
                account_type=AccountType(row.account_type),
                entry_type=EntryType(row.entry_type),
                amount=row.amount,
                asset=row.asset,
                reference_type=(
                    LedgerReferenceType(row.reference_type) if row.reference_type else None
                ),
                reference_id=row.reference_id,
                description=row.description,
                posted_at=row.posted_at,
            )
            for row in self._session.execute(statement).all()
        ]


def account_types_for(user_entries: Sequence[LedgerEntry]) -> set[AccountType]:
    return {entry.account_type for entry in user_entries}
