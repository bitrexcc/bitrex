"""``GET /api/plans`` response schema (``docs/API.md`` section 9.1).

Field names are snake_case internally with camelCase aliases, so ``docs/API.md`` is reproduced
byte-for-byte on the wire without mixed-case Python identifiers.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PlanResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    plan_id: str = Field(alias="planId")
    name: str
    description: str
    price_monthly: str = Field(alias="priceMonthly")
    currency: str
    features: list[str]
    is_default: bool = Field(alias="isDefault")
    active: bool


class PlansResponse(BaseModel):
    plans: list[PlanResponse]
