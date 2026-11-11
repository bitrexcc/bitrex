"""Pure domain entities and their invariants.

Only fields documented in ``docs/DATABASE.md`` / ``docs/API.md`` are modelled. Fields whose meaning
depends on an undecided ADR are deliberately absent: there is no ``Session`` (ADR-017), no
``contract_size``/``margin_mode``/``leverage`` on positions (ADR-011/023/024), and no fee or funding
policy objects (ADR-009/010). Omitting a field is not a decision about its value.

Account status and roles are evaluated independently of entitlements (ADR-018): a blocked user with
a paid plan is still blocked.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final

from bitrex.domain.exceptions import AccountBlocked, ValidationError, VersionConflict
from bitrex.domain.value_objects import (
    AccountStatus,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionStatus,
    SubscriptionStatus,
)

ADMIN_ROLE: Final[str] = "admin"


@dataclass(frozen=True, slots=True)
class User:
    user_id: str
    email: str
    status: AccountStatus
    roles: frozenset[str]
    created_at: datetime
    display_name: str | None = None

    @property
    def is_blocked(self) -> bool:
        return self.status is AccountStatus.BLOCKED

    @property
    def is_active(self) -> bool:
        return self.status is AccountStatus.ACTIVE

    def has_role(self, role: str) -> bool:
        return role in self.roles

    def require_active(self) -> None:
        """Fail closed: a blocked or closed account may not act."""
        if not self.is_active:
            raise AccountBlocked()


@dataclass(frozen=True, slots=True)
class Order:
    """``docs/DATABASE.md`` section 5.2, decision-independent columns only."""

    order_id: str
    user_id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    status: OrderStatus
    quantity: Decimal
    filled_quantity: Decimal
    created_at: datetime
    version: int = 1
    price: Decimal | None = None
    client_order_id: str | None = None

    @property
    def remaining_quantity(self) -> Decimal:
        return self.quantity - self.filled_quantity


@dataclass(frozen=True, slots=True)
class Position:
    """``docs/DATABASE.md`` section 5.3, decision-independent columns only.

    ``position_side``/one-way-vs-hedge (ADR-007), leverage and margin mode (ADR-011/024) and
    liquidation price (ADR-006/012) are intentionally not modelled here.
    """

    position_id: str
    user_id: str
    symbol: str
    status: PositionStatus
    quantity: Decimal
    entry_price: Decimal
    opened_at: datetime
    version: int = 1


@dataclass(frozen=True, slots=True)
class FeatureFlag:
    """ADR-019: DB-backed operational switch with a safe default and an auditable version."""

    key: str
    description: str
    enabled: bool
    default_value: bool
    version: int
    updated_at: datetime
    updated_by: str | None = None

    def __post_init__(self) -> None:
        if not self.key:
            raise ValidationError("feature flag key is required.")
        if not self.description:
            raise ValidationError("An undescribed flag is unmaintainable.")
        if self.version < 0:
            raise ValidationError("version must be non-negative.")

    @property
    def effective(self) -> bool:
        return self.enabled

    def with_value(
        self,
        enabled: bool,
        *,
        expected_version: int,
        actor_id: str,
        occurred_at: datetime,
    ) -> FeatureFlag:
        """Optimistic-concurrency update (``docs/API.md`` section 2.11)."""
        if expected_version != self.version:
            raise VersionConflict(
                "The feature flag changed since you read it.",
                details=[
                    {
                        "field": "version",
                        "issue": "stale",
                        "meta": {"expected": expected_version, "current": self.version},
                    }
                ],
            )
        return FeatureFlag(
            key=self.key,
            description=self.description,
            enabled=enabled,
            default_value=self.default_value,
            version=self.version + 1,
            updated_at=occurred_at,
            updated_by=actor_id,
        )


@dataclass(frozen=True, slots=True)
class Plan:
    """``docs/API.md`` section 9.1. ``price_monthly`` is informational; no billing exists."""

    plan_id: str
    name: str
    description: str
    price_monthly: Decimal
    currency: str
    features: tuple[str, ...]
    is_default: bool
    active: bool


@dataclass(frozen=True, slots=True)
class Subscription:
    """``docs/DATABASE.md`` section 6.3 / ``docs/API.md`` section 9.2."""

    user_id: str
    plan_id: str
    status: SubscriptionStatus
    started_at: datetime
    current_period_end: datetime | None = None
    cancel_at_period_end: bool = False
