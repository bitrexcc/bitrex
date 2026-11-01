"""Plans and subscriptions (ADR-0023). No pricing, no billing, no payment provider."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID


class SubscriptionStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True, slots=True)
class PlanFeature:
    feature_key: str
    limit_value: Decimal | None = None
    limit_unit: str | None = None


@dataclass(frozen=True, slots=True)
class Plan:
    id: UUID
    code: str
    name: str
    description: str | None
    is_default: bool
    is_active: bool
    features: tuple[PlanFeature, ...]


@dataclass(frozen=True, slots=True)
class Subscription:
    id: UUID
    user_id: UUID
    plan: Plan
    status: SubscriptionStatus
    started_at: datetime
    current_period_end: datetime | None
    canceled_at: datetime | None
