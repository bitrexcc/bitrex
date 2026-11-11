"""``GET /api/plans`` — public plan catalogue (``docs/API.md`` section 9.1, ADR-018).

Billing does not exist. ``price_monthly`` is informational and is serialized as a decimal string.
"""

from __future__ import annotations

from bitrex.application.ports import IPlanRepository
from bitrex.domain.entities import Plan


class ListPlans:
    def __init__(self, *, plans: IPlanRepository) -> None:
        self._plans = plans

    async def execute(self) -> tuple[Plan, ...]:
        return tuple(await self._plans.list_active())
