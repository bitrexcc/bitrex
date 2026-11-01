"""Plans, subscription and entitlement read use cases (ADR-0023, ADR-0018).

Subscription state does not imply feature availability: features are resolved through the entitlement
service, which combines the plan's feature rows with operational feature flags.
"""

from __future__ import annotations

from uuid import UUID

from bitrex.application.ports.entitlements import IEntitlementService
from bitrex.application.ports.repositories import IUnitOfWork
from bitrex.domain.entitlements import EntitlementDecision
from bitrex.domain.errors import NotFound
from bitrex.domain.subscriptions import Plan, Subscription


class PlanService:
    def __init__(self, *, uow: IUnitOfWork, entitlements: IEntitlementService) -> None:
        self._uow = uow
        self._entitlements = entitlements

    def list_plans(self) -> list[Plan]:
        return [plan for plan in self._uow.plans.list_plans() if plan.is_active]

    def subscription(self, user_id: UUID) -> Subscription:
        subscription = self._uow.plans.get_active_subscription(user_id)
        if subscription is None:
            raise NotFound("This user has no active subscription.")
        return subscription

    def entitlements(self, user_id: UUID) -> list[EntitlementDecision]:
        return list(self._entitlements.list_decisions(user_id))

    def check(self, user_id: UUID, feature_key: str) -> EntitlementDecision:
        return self._entitlements.check(user_id, feature_key)
