"""``GET /api/plans`` (``docs/API.md`` section 9.1).

Public, read-only, and fully decided by ADR-018 (ACCEPTED). This is the only route wired so far:
every other documented endpoint depends on an unresolved ADR (see
``backend/docs/proposals/``).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request

from bitrex.domain.value_objects import plain
from bitrex.presentation.schemas.plans import PlanResponse, PlansResponse
from bitrex.presentation.validation import ensure_known_query_params
from bitrex.presentation.wiring.container import Container
from bitrex.presentation.wiring.dependencies import get_container

router = APIRouter(prefix="/api", tags=["plans"])

_NO_QUERY_PARAMETERS: frozenset[str] = frozenset()

ContainerDep = Annotated[Container, Depends(get_container)]


@router.get("/plans", response_model=PlansResponse, response_model_by_alias=True)
async def get_plans(
    request: Request,
    container: ContainerDep,
) -> PlansResponse:
    # validate -> call one use case -> map result -> return
    ensure_known_query_params(request, _NO_QUERY_PARAMETERS)
    plans = await container.list_plans.execute()
    return PlansResponse(
        plans=[
            PlanResponse(
                planId=plan.plan_id,
                name=plan.name,
                description=plan.description,
                priceMonthly=plain(plan.price_monthly),
                currency=plan.currency,
                features=list(plan.features),
                isDefault=plan.is_default,
                active=plan.active,
            )
            for plan in plans
        ]
    )
