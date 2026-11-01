"""Database-backed entitlement resolution (ADR-0018).

Resolution order:

1. A feature flag that is **off** denies the feature (operational kill switch), source ``FLAG``.
2. A feature granted by the active plan allows it, source ``PLAN``.
3. A feature flag that is on but not granted by the plan allows it, source ``FLAG``.
4. Otherwise the decision is denied with source ``DEFAULT`` — unknown features are never allowed by
   accident.

The initial ``FREE`` plan grants every implemented feature key (ADR-0018), so denials indicate either
an operational flag change or a real defect and are surfaced, never swallowed.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from bitrex.application.ports.repositories import IUnitOfWork
from bitrex.domain.entitlements import (
    IMPLEMENTED_FEATURE_KEYS,
    EntitlementDecision,
    EntitlementSource,
)


class DatabaseEntitlementService:
    def __init__(self, uow: IUnitOfWork) -> None:
        self._uow = uow

    def check(self, user_id: UUID, feature_key: str) -> EntitlementDecision:
        flag = self._uow.flags.get(feature_key)
        if flag is not None and not flag.enabled:
            return EntitlementDecision(
                feature_key=feature_key,
                allowed=False,
                source=EntitlementSource.FLAG,
                reason="feature flag disabled",
            )

        subscription = self._uow.plans.get_active_subscription(user_id)
        if subscription is not None:
            granted = self._uow.plans.feature_keys_for_plan(subscription.plan.id)
            if feature_key in granted:
                return EntitlementDecision(
                    feature_key=feature_key,
                    allowed=True,
                    source=EntitlementSource.PLAN,
                    reason=f"granted by plan {subscription.plan.code}",
                )

        if flag is not None and flag.enabled:
            return EntitlementDecision(
                feature_key=feature_key,
                allowed=True,
                source=EntitlementSource.FLAG,
                reason="feature flag enabled",
            )

        return EntitlementDecision(
            feature_key=feature_key,
            allowed=False,
            source=EntitlementSource.DEFAULT,
            reason="not granted by the current plan",
        )

    def list_decisions(self, user_id: UUID) -> Sequence[EntitlementDecision]:
        return [self.check(user_id, key) for key in IMPLEMENTED_FEATURE_KEYS]
