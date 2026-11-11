"""Seeded plan catalogue for ``GET /api/plans``.

This is **seed data**, not a stub adapter: it returns the exact plan documented in ``docs/API.md``
section 9.1 and mandated by ADR-018 (ACCEPTED — the free plan grants every currently implemented
feature). It does not pretend to read a database. It is replaced by a PostgreSQL-backed
``IPlanRepository`` when the ``plans`` migration ships; that migration is intentionally deferred
until the identity schema decision (ADR-017) is made, so the plan/user relationship is stable.
"""

from __future__ import annotations

from decimal import Decimal

from bitrex.domain.entities import Plan
from bitrex.domain.value_objects import KNOWN_FEATURES


class SeededPlanRepository:
    """Implements ``IPlanRepository`` from the documented default plan."""

    def __init__(self, *, default_plan_key: str) -> None:
        self._default_plan_key = default_plan_key

    def _default_plan(self) -> Plan:
        return Plan(
            plan_id=self._default_plan_key,
            name="Free",
            description="All currently implemented features.",
            price_monthly=Decimal("0.00"),
            currency="USD",
            features=KNOWN_FEATURES,
            is_default=True,
            active=True,
        )

    async def list_active(self) -> tuple[Plan, ...]:
        return (self._default_plan(),)

    async def get_default(self) -> Plan | None:
        return self._default_plan()
