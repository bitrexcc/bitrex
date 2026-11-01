"""Plans, subscription and entitlement wire schemas (``docs/API.md`` §7.5, §13)."""

from __future__ import annotations

from uuid import UUID

from bitrex.domain.entitlements import EntitlementSource
from bitrex.domain.subscriptions import SubscriptionStatus
from bitrex.presentation.schemas.common import CamelModel, DecimalString, Timestamp


class PlanFeatureSchema(CamelModel):
    feature_key: str
    limit_value: DecimalString | None = None
    limit_unit: str | None = None


class PlanSchema(CamelModel):
    id: UUID
    code: str
    name: str
    description: str | None
    features: list[PlanFeatureSchema]
    is_default: bool


class SubscriptionSchema(CamelModel):
    plan: PlanSchema
    status: SubscriptionStatus
    started_at: Timestamp
    current_period_end: Timestamp | None


class EntitlementSchema(CamelModel):
    feature_key: str
    allowed: bool
    source: EntitlementSource
    reason: str | None
