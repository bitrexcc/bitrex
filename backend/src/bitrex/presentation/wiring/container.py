"""Composition root.

This is the ONLY presentation module that may import infrastructure
(``backend/AGENTS.md`` section 3.4; enforced by ``scripts/check_architecture.py``).

Only adapters that genuinely exist are wired. Ports whose production implementations are blocked
by ADR-014 (market data), ADR-017 (sessions), ADR-009/011/023/024 (trading) or by the missing
schema migrations have no production adapter here and no route — §4.3 of ``docs/ARCHITECTURE.md``
forbids placeholder adapters that pretend to be integrated.
"""

from __future__ import annotations

from dataclasses import dataclass

from bitrex.application.ports import IClock, IIdGenerator
from bitrex.application.use_cases.plans import ListPlans
from bitrex.infrastructure.clock import SystemClock
from bitrex.infrastructure.config import Settings
from bitrex.infrastructure.ids import Uuid7Generator
from bitrex.infrastructure.observability import configure_logging
from bitrex.infrastructure.plans import SeededPlanRepository


@dataclass(frozen=True, slots=True)
class Container:
    settings: Settings
    clock: IClock
    ids: IIdGenerator
    list_plans: ListPlans


def build_container(settings: Settings | None = None) -> Container:
    resolved = settings or Settings()
    configure_logging("INFO")
    clock: IClock = SystemClock()
    ids: IIdGenerator = Uuid7Generator(clock)
    plan_repository = SeededPlanRepository(default_plan_key=resolved.default_plan_key)
    return Container(
        settings=resolved,
        clock=clock,
        ids=ids,
        list_plans=ListPlans(plans=plan_repository),
    )
