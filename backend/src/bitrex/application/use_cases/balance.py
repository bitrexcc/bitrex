"""Derive account balances by folding the append-only ledger.

Deliberately partial: ``docs/API.md`` section 7.2 also requires ``equity`` and ``unrealizedPnl``,
whose computation needs a mark-price source (ADR-006) and a margin policy (ADR-011), both
DECISION REQUIRED. This use case therefore returns only ledger-derived figures and must not be
wired to a route that claims to return the full balance response.
"""

from __future__ import annotations

from dataclasses import dataclass

from bitrex.application.dto import AccountBalanceLine, LedgerBalanceView
from bitrex.application.ports import IClock, ILedgerRepository, IUserRepository
from bitrex.domain.exceptions import NotFound
from bitrex.domain.ledger import balances_by_kind
from bitrex.domain.value_objects import ZERO, LedgerAccountKind


@dataclass(frozen=True, slots=True)
class BalanceQuery:
    user_id: str
    currency: str = "USDT"


class GetDerivedBalance:
    def __init__(
        self,
        *,
        users: IUserRepository,
        ledger: ILedgerRepository,
        clock: IClock,
    ) -> None:
        self._users = users
        self._ledger = ledger
        self._clock = clock

    async def execute(self, query: BalanceQuery) -> LedgerBalanceView:
        # 1. Authorization: identity arrives already authenticated from Presentation.
        # 2. Entitlement: not a premium-capable action (reading one's own balance).
        # 3. Account status (blocked => reject), evaluated independently of any plan.
        user = await self._users.get(query.user_id)
        if user is None:
            raise NotFound("Account not found.")
        user.require_active()

        # 4. Load aggregates through ports.
        entries = [
            entry
            for entry in await self._ledger.entries_for_user(query.user_id)
            if entry.currency == query.currency
        ]

        # 5. Domain logic: balances are derived, never read from a mutable balance column.
        by_kind = balances_by_kind(entries)
        wallet = by_kind.get(LedgerAccountKind.WALLET, ZERO)
        available = by_kind.get(LedgerAccountKind.AVAILABLE, ZERO)
        reserved = by_kind.get(LedgerAccountKind.RESERVED_MARGIN, ZERO)

        # 6/7. Read-only: no writes, no events, no unit of work.
        # 8. Result DTO.
        return LedgerBalanceView(
            currency=query.currency,
            wallet=wallet,
            available=available,
            reserved_margin=reserved,
            as_of=self._clock.now(),
            accounts=(
                AccountBalanceLine(kind=LedgerAccountKind.AVAILABLE.value, balance=available),
                AccountBalanceLine(kind=LedgerAccountKind.RESERVED_MARGIN.value, balance=reserved),
            ),
        )
