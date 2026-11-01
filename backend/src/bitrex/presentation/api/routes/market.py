"""Market data endpoints (``docs/API.md`` §10)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from bitrex.domain.errors import ValidationError
from bitrex.domain.instruments import InstrumentStatus
from bitrex.presentation.dependencies import CurrentAuth, ServiceBundle
from bitrex.presentation.mappers import (
    instrument_schema,
    market_price_schema,
    market_status_schema,
    pagination_schema,
)
from bitrex.presentation.middleware import StrictQueryRoute
from bitrex.presentation.schemas.common import PaginatedResponse, PaginationSchema
from bitrex.presentation.schemas.market import (
    InstrumentSchema,
    MarketPriceSchema,
    MarketStatusSchema,
)

router = APIRouter(route_class=StrictQueryRoute, prefix="/market", tags=["market"])

MAX_PRICE_BATCH = 50


@router.get("/prices", response_model=PaginatedResponse[MarketPriceSchema])
def prices(
    auth: CurrentAuth,
    services: ServiceBundle,
    instrument_ids: Annotated[list[UUID] | None, Query(alias="instrumentIds")] = None,
) -> PaginatedResponse[MarketPriceSchema]:
    requested = instrument_ids or []
    if len(requested) > MAX_PRICE_BATCH:
        raise ValidationError(f"At most {MAX_PRICE_BATCH} instruments may be requested at once.")

    snapshot = services.market.prices(requested)
    items = [market_price_schema(quote) for quote in snapshot.quotes]
    return PaginatedResponse[MarketPriceSchema](
        data=items,
        pagination=PaginationSchema(limit=len(items), has_more=False, next_cursor=None),
    )


@router.get("/instruments", response_model=PaginatedResponse[InstrumentSchema])
def instruments(
    auth: CurrentAuth,
    services: ServiceBundle,
    status_filter: Annotated[list[InstrumentStatus] | None, Query(alias="status")] = None,
    q: str | None = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[InstrumentSchema]:
    page = services.market.list_instruments(
        statuses=status_filter or [InstrumentStatus.ACTIVE],
        q=q,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[InstrumentSchema](
        data=[instrument_schema(instrument) for instrument in page.items],
        pagination=pagination_schema(page),
    )


@router.get("/status", response_model=MarketStatusSchema)
def market_status(auth: CurrentAuth, services: ServiceBundle) -> MarketStatusSchema:
    return market_status_schema(services.market.status())
