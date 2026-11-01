"""Administration endpoints (``docs/API.md`` §14).

Every route depends on ``AdminAuth``: a valid access token **and** the admin role, enforced on the
backend. Route visibility in the UI is not authorization. Mutations require an ``Idempotency-Key`` and
write an ``admin_actions`` audit row (including denials).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response, status
from fastapi.responses import JSONResponse

from bitrex.application import limits, validation
from bitrex.domain.errors import DomainError, ValidationError
from bitrex.domain.identity import UserStatus
from bitrex.domain.operations import AdminOutcome, ErrorSeverity
from bitrex.domain.orders import OrderStatus, OrderType
from bitrex.domain.positions import PositionStatus
from bitrex.presentation.composition import database_ping
from bitrex.presentation.dependencies import (
    AdminAuth,
    ContainerDep,
    ServiceBundle,
    Uow,
    get_correlation_id,
)
from bitrex.presentation.idempotency import build_idempotency, remember, replay
from bitrex.presentation.mappers import (
    admin_action_schema,
    admin_fill_schema,
    admin_order_schema,
    admin_position_schema,
    admin_user_detail_schema,
    admin_user_summary_schema,
    error_log_schema,
    event_schema,
    fixed_pagination,
    flag_schema,
    pagination_schema,
    trade_stats_schema,
)
from bitrex.presentation.middleware import StrictQueryRoute
from bitrex.presentation.schemas.admin import (
    AdminActionSchema,
    AdminErrorSchema,
    AdminEventSchema,
    AdminFeatureFlagSchema,
    AdminFillSchema,
    AdminOrderSchema,
    AdminPositionSchema,
    AdminUserDetailSchema,
    AdminUserSummarySchema,
    BlockUserRequestSchema,
    SystemStatusDatabaseSchema,
    SystemStatusMarketDataSchema,
    SystemStatusSchema,
    TradeStatsSchema,
    UpdateFeatureFlagRequestSchema,
)
from bitrex.presentation.schemas.common import PaginatedResponse

router = APIRouter(route_class=StrictQueryRoute, prefix="/admin", tags=["admin"])

IdempotencyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


@router.get("/users", response_model=PaginatedResponse[AdminUserSummarySchema])
def list_users(
    auth: AdminAuth,
    services: ServiceBundle,
    q: str | None = None,
    status_filter: Annotated[list[UserStatus] | None, Query(alias="status")] = None,
    has_open_positions: Annotated[bool | None, Query(alias="hasOpenPositions")] = None,
    registered_from: Annotated[datetime | None, Query(alias="registeredFrom")] = None,
    registered_to: Annotated[datetime | None, Query(alias="registeredTo")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[AdminUserSummarySchema]:
    page = services.admin.list_users(
        actor=auth.user,
        q=q,
        statuses=status_filter or [],
        has_open_positions=has_open_positions,
        registered_from=registered_from,
        registered_to=registered_to,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[AdminUserSummarySchema](
        data=[admin_user_summary_schema(summary) for summary in page.items],
        pagination=pagination_schema(page),
    )


@router.get("/users/{user_id}", response_model=AdminUserDetailSchema)
def get_user(
    user_id: UUID,
    auth: AdminAuth,
    services: ServiceBundle,
    correlation_id: Annotated[UUID | None, Depends(get_correlation_id)] = None,
) -> AdminUserDetailSchema:
    detail = services.admin.get_user(
        actor=auth.user, user_id=user_id, correlation_id=correlation_id
    )
    return admin_user_detail_schema(detail)


@router.post("/users/{user_id}/block", response_model=AdminUserSummarySchema)
def block_user(
    user_id: UUID,
    body: BlockUserRequestSchema,
    uow: Uow,
    services: ServiceBundle,
    auth: AdminAuth,
    idempotency_key: IdempotencyHeader = None,
) -> Response:
    reason = validation.validate_reason(body.reason)
    request = build_idempotency(
        header_value=idempotency_key,
        user_id=auth.user.id,
        route=f"POST /admin/users/{user_id}/block",
        body={"reason": reason},
    )
    stored = replay(request, services.idempotency, uow)
    if stored is not None:
        return stored

    try:
        summary = services.admin.block_user(
            actor=auth.user, user_id=user_id, reason=reason, correlation_id=None
        )
    except DomainError:
        # A refused action is still audited inside the service; the audit row must survive the
        # rejected request, so commit before the error propagates.
        uow.commit()
        raise
    payload = admin_user_summary_schema(summary).model_dump(mode="json", by_alias=True)
    remember(
        request=request,
        service=services.idempotency,
        status_code=status.HTTP_200_OK,
        payload=payload,
    )
    uow.commit()
    return JSONResponse(status_code=status.HTTP_200_OK, content=payload)


@router.post("/users/{user_id}/unblock", response_model=AdminUserSummarySchema)
def unblock_user(
    user_id: UUID,
    body: BlockUserRequestSchema,
    uow: Uow,
    services: ServiceBundle,
    auth: AdminAuth,
    idempotency_key: IdempotencyHeader = None,
) -> Response:
    reason = validation.validate_reason(body.reason)
    request = build_idempotency(
        header_value=idempotency_key,
        user_id=auth.user.id,
        route=f"POST /admin/users/{user_id}/unblock",
        body={"reason": reason},
    )
    stored = replay(request, services.idempotency, uow)
    if stored is not None:
        return stored

    try:
        summary = services.admin.unblock_user(
            actor=auth.user, user_id=user_id, reason=reason, correlation_id=None
        )
    except DomainError:
        uow.commit()
        raise
    payload = admin_user_summary_schema(summary).model_dump(mode="json", by_alias=True)
    remember(
        request=request,
        service=services.idempotency,
        status_code=status.HTTP_200_OK,
        payload=payload,
    )
    uow.commit()
    return JSONResponse(status_code=status.HTTP_200_OK, content=payload)


@router.get("/events", response_model=PaginatedResponse[AdminEventSchema])
def list_events(
    auth: AdminAuth,
    services: ServiceBundle,
    event_type: Annotated[list[str] | None, Query(alias="eventType")] = None,
    user_id: Annotated[UUID | None, Query(alias="userId")] = None,
    aggregate_type: Annotated[str | None, Query(alias="aggregateType")] = None,
    aggregate_id: Annotated[UUID | None, Query(alias="aggregateId")] = None,
    correlation_id: Annotated[UUID | None, Query(alias="correlationId")] = None,
    event_id: Annotated[UUID | None, Query(alias="eventId")] = None,
    occurred_from: Annotated[datetime | None, Query(alias="from")] = None,
    occurred_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[AdminEventSchema]:
    if occurred_from or occurred_to:
        validation.validate_window(occurred_from, occurred_to, max_days=limits.EVENT_WINDOW_DAYS)
    page = services.admin.list_events(
        actor=auth.user,
        event_types=event_type or [],
        user_id=user_id,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        correlation_id=correlation_id,
        event_id=event_id,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[AdminEventSchema](
        data=[event_schema(event) for event in page.items],
        pagination=pagination_schema(page),
    )


@router.get("/orders", response_model=PaginatedResponse[AdminOrderSchema])
def list_orders(
    auth: AdminAuth,
    services: ServiceBundle,
    user_id: Annotated[UUID | None, Query(alias="userId")] = None,
    instrument_id: Annotated[UUID | None, Query(alias="instrumentId")] = None,
    status_filter: Annotated[list[OrderStatus] | None, Query(alias="status")] = None,
    type_filter: Annotated[OrderType | None, Query(alias="type")] = None,
    created_from: Annotated[datetime | None, Query(alias="from")] = None,
    created_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[AdminOrderSchema]:
    page = services.admin.list_orders(
        actor=auth.user,
        user_id=user_id,
        instrument_id=instrument_id,
        statuses=status_filter or [],
        order_type=type_filter,
        created_from=created_from,
        created_to=created_to,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[AdminOrderSchema](
        data=[admin_order_schema(row) for row in page.items],
        pagination=pagination_schema(page),
    )


@router.get("/positions", response_model=PaginatedResponse[AdminPositionSchema])
def list_positions(
    auth: AdminAuth,
    services: ServiceBundle,
    status_filter: Annotated[list[PositionStatus] | None, Query(alias="status")] = None,
    user_id: Annotated[UUID | None, Query(alias="userId")] = None,
    instrument_id: Annotated[UUID | None, Query(alias="instrumentId")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[AdminPositionSchema]:
    page = services.admin.list_positions(
        actor=auth.user,
        statuses=status_filter or [PositionStatus.OPEN],
        user_id=user_id,
        instrument_id=instrument_id,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[AdminPositionSchema](
        data=[admin_position_schema(row) for row in page.items],
        pagination=pagination_schema(page),
    )


@router.get("/trades/stats", response_model=TradeStatsSchema)
def trade_stats(
    auth: AdminAuth,
    services: ServiceBundle,
    window_from: Annotated[datetime | None, Query(alias="from")] = None,
    window_to: Annotated[datetime | None, Query(alias="to")] = None,
    instrument_id: Annotated[UUID | None, Query(alias="instrumentId")] = None,
) -> TradeStatsSchema:
    if (window_from is None) != (window_to is None):
        raise ValidationError("`from` and `to` must be provided together.")

    if window_from is None or window_to is None:
        default_from, default_to = services.admin.default_stats_window()
        window_from, window_to = default_from, default_to
    else:
        validation.validate_window(window_from, window_to, max_days=366)

    stats = services.admin.trade_stats(
        actor=auth.user,
        window_from=window_from,
        window_to=window_to,
        instrument_id=instrument_id,
    )
    return trade_stats_schema(stats)


@router.get("/trades", response_model=PaginatedResponse[AdminFillSchema])
def list_trades(
    auth: AdminAuth,
    services: ServiceBundle,
    user_id: Annotated[UUID | None, Query(alias="userId")] = None,
    instrument_id: Annotated[UUID | None, Query(alias="instrumentId")] = None,
    order_id: Annotated[UUID | None, Query(alias="orderId")] = None,
    executed_from: Annotated[datetime | None, Query(alias="from")] = None,
    executed_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[AdminFillSchema]:
    page = services.admin.list_trades(
        actor=auth.user,
        user_id=user_id,
        instrument_id=instrument_id,
        order_id=order_id,
        executed_from=executed_from,
        executed_to=executed_to,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[AdminFillSchema](
        data=[admin_fill_schema(row) for row in page.items],
        pagination=pagination_schema(page),
    )


@router.get("/system/status", response_model=SystemStatusSchema)
def system_status(
    auth: AdminAuth,
    services: ServiceBundle,
    container: ContainerDep,
) -> SystemStatusSchema:
    ok, latency = database_ping(container.session_factory)
    uptime = int((container.clock.now() - container.started_at).total_seconds())
    view = services.admin.system_status(
        actor=auth.user,
        database_status="OK" if ok else "DOWN",
        database_latency_ms=latency,
        uptime_seconds=max(uptime, 0),
    )
    return SystemStatusSchema(
        database=SystemStatusDatabaseSchema(
            status=view.database_status, latency_ms=view.database_latency_ms
        ),
        market_data=SystemStatusMarketDataSchema(
            status=view.market_data.status,
            provider=view.market_data.provider,
            last_update_at=view.market_data.last_update_at,
            staleness_seconds=view.market_data.staleness_seconds,
        ),
        trading_enabled=view.trading_enabled,
        app_version=view.app_version,
        server_time=view.server_time,
        uptime_seconds=view.uptime_seconds,
    )


@router.get("/system/errors", response_model=PaginatedResponse[AdminErrorSchema])
def system_errors(
    auth: AdminAuth,
    services: ServiceBundle,
    severity: Annotated[list[ErrorSeverity] | None, Query()] = None,
    occurred_from: Annotated[datetime | None, Query(alias="from")] = None,
    occurred_to: Annotated[datetime | None, Query(alias="to")] = None,
    request_id: Annotated[str | None, Query(alias="requestId")] = None,
    correlation_id: Annotated[str | None, Query(alias="correlationId")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[AdminErrorSchema]:
    page = services.admin.list_errors(
        actor=auth.user,
        severities=severity or [],
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        request_id=request_id,
        correlation_id=correlation_id,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[AdminErrorSchema](
        data=[error_log_schema(entry) for entry in page.items],
        pagination=pagination_schema(page),
    )


@router.get("/feature-flags", response_model=PaginatedResponse[AdminFeatureFlagSchema])
def list_feature_flags(
    auth: AdminAuth, services: ServiceBundle
) -> PaginatedResponse[AdminFeatureFlagSchema]:
    flags = services.admin.list_flags(actor=auth.user)
    items = [flag_schema(flag) for flag in flags]
    return PaginatedResponse[AdminFeatureFlagSchema](
        data=items,
        pagination=fixed_pagination(len(items)),
    )


@router.patch("/feature-flags/{key}", response_model=AdminFeatureFlagSchema)
def update_feature_flag(
    key: str,
    body: UpdateFeatureFlagRequestSchema,
    uow: Uow,
    services: ServiceBundle,
    auth: AdminAuth,
    idempotency_key: IdempotencyHeader = None,
) -> Response:
    reason = validation.validate_reason(body.reason)
    request = build_idempotency(
        header_value=idempotency_key,
        user_id=auth.user.id,
        route=f"PATCH /admin/feature-flags/{key}",
        body={"enabled": body.enabled, "reason": reason},
    )
    stored = replay(request, services.idempotency, uow)
    if stored is not None:
        return stored

    try:
        flag = services.admin.update_flag(
            actor=auth.user, key=key, enabled=body.enabled, reason=reason, correlation_id=None
        )
    except DomainError:
        uow.commit()
        raise
    payload = flag_schema(flag).model_dump(mode="json", by_alias=True)
    remember(
        request=request,
        service=services.idempotency,
        status_code=status.HTTP_200_OK,
        payload=payload,
    )
    uow.commit()
    return JSONResponse(status_code=status.HTTP_200_OK, content=payload)


@router.get("/actions", response_model=PaginatedResponse[AdminActionSchema])
def list_actions(
    auth: AdminAuth,
    services: ServiceBundle,
    actor_user_id: Annotated[UUID | None, Query(alias="actorUserId")] = None,
    target_type: Annotated[str | None, Query(alias="targetType")] = None,
    target_id: Annotated[UUID | None, Query(alias="targetId")] = None,
    action: Annotated[list[str] | None, Query()] = None,
    outcome: Annotated[list[AdminOutcome] | None, Query()] = None,
    correlation_id: Annotated[UUID | None, Query(alias="correlationId")] = None,
    occurred_from: Annotated[datetime | None, Query(alias="from")] = None,
    occurred_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[AdminActionSchema]:
    page = services.admin.list_actions(
        actor=auth.user,
        actor_user_id=actor_user_id,
        target_type=target_type,
        target_id=target_id,
        actions=action or [],
        outcomes=outcome or [],
        correlation_id=correlation_id,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[AdminActionSchema](
        data=[admin_action_schema(item) for item in page.items],
        pagination=pagination_schema(page),
    )
