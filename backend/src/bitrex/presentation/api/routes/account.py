"""Account endpoints (``docs/API.md`` §11). Read-only by design: there is no balance mutation API."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query

from bitrex.domain.ledger import EntryType, LedgerReferenceType
from bitrex.presentation.dependencies import CurrentAuth, ServiceBundle
from bitrex.presentation.mappers import (
    account_schema,
    balance_schema,
    ledger_entry_schema,
    pagination_schema,
)
from bitrex.presentation.middleware import StrictQueryRoute
from bitrex.presentation.schemas.account import AccountSchema, BalanceSchema, LedgerEntrySchema
from bitrex.presentation.schemas.common import PaginatedResponse

router = APIRouter(route_class=StrictQueryRoute, prefix="/account", tags=["account"])


@router.get("", response_model=AccountSchema)
def get_account(auth: CurrentAuth, services: ServiceBundle) -> AccountSchema:
    return account_schema(services.account.get_account(auth.user.id))


@router.get("/balance", response_model=BalanceSchema)
def get_balance(auth: CurrentAuth, services: ServiceBundle) -> BalanceSchema:
    return balance_schema(services.account.balance(auth.user.id))


@router.get("/ledger", response_model=PaginatedResponse[LedgerEntrySchema])
def get_ledger(
    auth: CurrentAuth,
    services: ServiceBundle,
    posted_from: Annotated[datetime | None, Query(alias="from")] = None,
    posted_to: Annotated[datetime | None, Query(alias="to")] = None,
    entry_type: Annotated[list[EntryType] | None, Query(alias="entryType")] = None,
    reference_type: Annotated[LedgerReferenceType | None, Query(alias="referenceType")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[LedgerEntrySchema]:
    page = services.account.ledger(
        auth.user.id,
        entry_types=list(entry_type or []),
        reference_type=reference_type,
        posted_from=posted_from.isoformat() if posted_from else None,
        posted_to=posted_to.isoformat() if posted_to else None,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[LedgerEntrySchema](
        data=[ledger_entry_schema(entry) for entry in page.items],
        pagination=pagination_schema(page),
    )
