"""Plan, subscription and entitlement endpoints (``docs/API.md`` §13). No billing data exists."""

from __future__ import annotations

from fastapi import APIRouter

from bitrex.presentation.dependencies import CurrentAuth, ServiceBundle
from bitrex.presentation.mappers import plan_schema
from bitrex.presentation.middleware import StrictQueryRoute
from bitrex.presentation.schemas.billing import (
    EntitlementSchema,
    PlanSchema,
    SubscriptionSchema,
)
from bitrex.presentation.schemas.common import PaginatedResponse, PaginationSchema

router = APIRouter(route_class=StrictQueryRoute, tags=["billing"])


@router.get("/plans", response_model=PaginatedResponse[PlanSchema])
def list_plans(auth: CurrentAuth, services: ServiceBundle) -> PaginatedResponse[PlanSchema]:
    plans = services.plans.list_plans()
    items = [plan_schema(plan) for plan in plans]
    return PaginatedResponse[PlanSchema](
        data=items,
        pagination=PaginationSchema(limit=len(items), has_more=False, next_cursor=None),
    )


@router.get("/subscription", response_model=SubscriptionSchema)
def get_subscription(auth: CurrentAuth, services: ServiceBundle) -> SubscriptionSchema:
    subscription = services.plans.subscription(auth.user.id)
    return SubscriptionSchema(
        plan=plan_schema(subscription.plan),
        status=subscription.status,
        started_at=subscription.started_at,
        current_period_end=subscription.current_period_end,
    )


@router.get("/entitlements", response_model=PaginatedResponse[EntitlementSchema])
def list_entitlements(
    auth: CurrentAuth, services: ServiceBundle
) -> PaginatedResponse[EntitlementSchema]:
    decisions = services.plans.entitlements(auth.user.id)
    items = [
        EntitlementSchema(
            feature_key=decision.feature_key,
            allowed=decision.allowed,
            source=decision.source,
            reason=decision.reason,
        )
        for decision in decisions
    ]
    return PaginatedResponse[EntitlementSchema](
        data=items,
        pagination=PaginationSchema(limit=len(items), has_more=False, next_cursor=None),
    )
