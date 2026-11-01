"""Ledger posting recipes.

Balances are derived, never written. Every economic event becomes a balanced
:class:`~bitrex.domain.ledger.PlannedTransaction` with a stable idempotency key, so a retried
command cannot double-post (``docs/DATABASE.md`` §4.5).
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from bitrex.application.config import AppConfig
from bitrex.application.ports.repositories import IUnitOfWork
from bitrex.domain.errors import InternalError
from bitrex.domain.ledger import (
    AccountOwner,
    AccountType,
    Balances,
    EntryType,
    LedgerLeg,
    LedgerReferenceType,
    PlannedTransaction,
    TransactionType,
)
from bitrex.domain.money import quantize_money


class LedgerService:
    def __init__(self, uow: IUnitOfWork, config: AppConfig) -> None:
        self._uow = uow
        self._config = config

    @property
    def settlement_asset(self) -> str:
        return self._config.settlement_asset

    def ensure_user_accounts(self, user_id: UUID) -> None:
        for account_type in (
            AccountType.COLLATERAL,
            AccountType.RESERVED_MARGIN,
            AccountType.REALIZED_PNL,
        ):
            self._uow.ledger.ensure_account(
                owner=AccountOwner.USER,
                account_type=account_type,
                asset=self.settlement_asset,
                user_id=user_id,
            )

    def balances(self, user_id: UUID) -> Balances:
        return self._uow.ledger.balances(user_id, self.settlement_asset)

    def post_initial_grant(self, user_id: UUID, now: datetime) -> UUID | None:
        """Fund a new virtual account exactly once, keyed by user id."""

        amount = quantize_money(self._config.initial_virtual_balance)
        if amount <= 0:
            raise InternalError("The initial virtual balance must be positive.")

        self.ensure_user_accounts(user_id)
        return self._post(
            transaction_type=TransactionType.INITIAL_GRANT,
            entry_type=EntryType.INITIAL_GRANT,
            occurred_at=now,
            legs=(
                LedgerLeg(AccountType.COLLATERAL, amount, user_id),
                LedgerLeg(AccountType.VIRTUAL_MINT, -amount, None),
            ),
            idempotency_key=f"initial-grant:{user_id}",
            description="Initial virtual funds grant",
        )

    def reserve_margin(
        self,
        user_id: UUID,
        amount: Decimal,
        *,
        now: datetime,
        reference_type: LedgerReferenceType,
        reference_id: UUID,
        description: str,
        idempotency_key: str,
    ) -> UUID | None:
        value = quantize_money(amount)
        if value <= 0:
            return None
        return self._post(
            transaction_type=TransactionType.MARGIN_RESERVE,
            entry_type=EntryType.MARGIN_RESERVE,
            occurred_at=now,
            legs=(
                LedgerLeg(AccountType.COLLATERAL, -value, user_id),
                LedgerLeg(AccountType.RESERVED_MARGIN, value, user_id),
            ),
            reference_type=reference_type,
            reference_id=reference_id,
            description=description,
            idempotency_key=idempotency_key,
        )

    def release_margin(
        self,
        user_id: UUID,
        amount: Decimal,
        *,
        now: datetime,
        reference_type: LedgerReferenceType,
        reference_id: UUID,
        description: str,
        idempotency_key: str,
    ) -> UUID | None:
        value = quantize_money(amount)
        if value <= 0:
            return None
        return self._post(
            transaction_type=TransactionType.MARGIN_RELEASE,
            entry_type=EntryType.MARGIN_RELEASE,
            occurred_at=now,
            legs=(
                LedgerLeg(AccountType.RESERVED_MARGIN, -value, user_id),
                LedgerLeg(AccountType.COLLATERAL, value, user_id),
            ),
            reference_type=reference_type,
            reference_id=reference_id,
            description=description,
            idempotency_key=idempotency_key,
        )

    def charge_fee(
        self,
        user_id: UUID,
        fee: Decimal,
        *,
        now: datetime,
        reference_type: LedgerReferenceType,
        reference_id: UUID,
        idempotency_key: str,
    ) -> UUID | None:
        value = quantize_money(fee)
        if value <= 0:
            return None
        return self._post(
            transaction_type=TransactionType.FEE,
            entry_type=EntryType.FEE,
            occurred_at=now,
            legs=(
                LedgerLeg(AccountType.COLLATERAL, -value, user_id),
                LedgerLeg(AccountType.FEE_POOL, value, None),
            ),
            reference_type=reference_type,
            reference_id=reference_id,
            description="Trading fee",
            idempotency_key=idempotency_key,
        )

    def realize_pnl(
        self,
        user_id: UUID,
        pnl: Decimal,
        *,
        now: datetime,
        reference_type: LedgerReferenceType,
        reference_id: UUID,
        idempotency_key: str,
    ) -> UUID | None:
        """Move realized PnL into collateral against the simulated counterparty account."""

        value = quantize_money(pnl)
        if value == 0:
            return None
        return self._post(
            transaction_type=TransactionType.REALIZED_PNL,
            entry_type=EntryType.REALIZED_PNL,
            occurred_at=now,
            legs=(
                LedgerLeg(AccountType.COLLATERAL, value, user_id),
                LedgerLeg(AccountType.VIRTUAL_MINT, -value, None),
            ),
            reference_type=reference_type,
            reference_id=reference_id,
            description="Realized profit and loss",
            idempotency_key=idempotency_key,
        )

    def post_liquidation(
        self,
        user_id: UUID,
        *,
        released_margin: Decimal,
        pnl: Decimal,
        penalty: Decimal,
        now: datetime,
        position_id: UUID,
        idempotency_key: str,
    ) -> UUID | None:
        """Post the liquidation settlement: release margin, realize PnL, charge the penalty.

        When the combined result would drive collateral below zero, the uncovered remainder is
        absorbed by ``SYSTEM:INSURANCE_FUND`` instead of leaving a negative user balance
        (ADR-0015 proposed default; documented in ``change-requests``).
        """

        released = quantize_money(released_margin)
        realized = quantize_money(pnl)
        charged = quantize_money(penalty)

        # The user's position margin plus the realized result, minus the liquidation penalty, is what
        # returns to collateral. It is floored at zero: an isolated position can lose its margin but
        # must never leave a negative balance. Any uncovered remainder is absorbed by the insurance
        # fund and booked against the simulated counterparty.
        credit = max(released + realized - charged, Decimal(0))
        shortfall = max(charged - realized - released, Decimal(0))

        legs: list[LedgerLeg] = [LedgerLeg(AccountType.RESERVED_MARGIN, -released, user_id)]
        if credit > 0:
            legs.append(LedgerLeg(AccountType.COLLATERAL, credit, user_id))
        if charged > 0:
            legs.append(LedgerLeg(AccountType.FEE_POOL, charged, None))
        if realized != 0:
            legs.append(LedgerLeg(AccountType.VIRTUAL_MINT, -realized, None))
        if shortfall > 0:
            legs.append(LedgerLeg(AccountType.INSURANCE_FUND, -shortfall, None))

        return self._post(
            transaction_type=TransactionType.LIQUIDATION,
            entry_type=EntryType.LIQUIDATION_ADJUSTMENT,
            occurred_at=now,
            legs=tuple(legs),
            reference_type=LedgerReferenceType.POSITION,
            reference_id=position_id,
            description="Liquidation settlement",
            idempotency_key=idempotency_key,
        )

    # --- internals -------------------------------------------------------------------------

    def _post(
        self,
        *,
        transaction_type: TransactionType,
        entry_type: EntryType,
        occurred_at: datetime,
        legs: tuple[LedgerLeg, ...],
        idempotency_key: str | None = None,
        reference_type: LedgerReferenceType | None = None,
        reference_id: UUID | None = None,
        description: str | None = None,
    ) -> UUID | None:
        if len(legs) < 2:
            raise InternalError("A ledger transaction requires at least two legs.")
        transaction = PlannedTransaction(
            transaction_type=transaction_type,
            asset=self.settlement_asset,
            occurred_at=occurred_at,
            legs=legs,
            entry_type=entry_type,
            reference_type=reference_type,
            reference_id=reference_id,
            description=description,
            idempotency_key=idempotency_key,
        )
        return self._uow.ledger.append(transaction)
