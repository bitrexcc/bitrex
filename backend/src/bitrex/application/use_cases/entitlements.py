"""Resolve entitlements (``docs/API.md`` section 9.3, ADR-018).

The entitlement port is called once per known feature key, even though the free plan currently
allows everything. ADR-018 explicitly requires tests to assert that the **call happens**, not merely
that the result is ``True``.
"""

from __future__ import annotations

from dataclasses import dataclass

from bitrex.application.dto import EntitlementDecision
from bitrex.application.ports import IClock, IEntitlementService, IUserRepository
from bitrex.domain.exceptions import NotFound
from bitrex.domain.value_objects import KNOWN_FEATURES, utc_iso


@dataclass(frozen=True, slots=True)
class EntitlementsResult:
    user_id: str
    account_status: str
    plan_id: str
    entitlements: tuple[EntitlementDecision, ...]
    evaluated_at: str


class ResolveEntitlements:
    def __init__(
        self,
        *,
        users: IUserRepository,
        entitlements: IEntitlementService,
        clock: IClock,
        default_plan_key: str,
    ) -> None:
        self._users = users
        self._entitlements = entitlements
        self._clock = clock
        self._default_plan_key = default_plan_key

    async def execute(self, user_id: str) -> EntitlementsResult:
        # 1. Already authenticated upstream.
        # 2. Entitlement is evaluated below, explicitly, per feature key.
        # 3. Account status first and independently: a blocked paid user is blocked.
        user = await self._users.get(user_id)
        if user is None:
            raise NotFound("Account not found.")
        user.require_active()

        decisions: list[EntitlementDecision] = []
        for feature_key in KNOWN_FEATURES:
            decisions.append(await self._entitlements.check(user_id, feature_key))

        return EntitlementsResult(
            user_id=user_id,
            account_status=user.status.value,
            plan_id=self._default_plan_key,
            entitlements=tuple(decisions),
            evaluated_at=utc_iso(self._clock.now()),
        )
