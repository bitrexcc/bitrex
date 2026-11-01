"""Trading endpoints: orders, positions and trades (``docs/API.md`` §12).

Routes translate and delegate. All validation of precision, margin, leverage, entitlements and risk
happens in the application/domain layers; a route never computes a financial value.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Response, status
from fastapi.responses import JSONResponse

from bitrex.application.commands import (
    ClosePositionCommand,
    PlaceOrderCommand,
    ProtectiveOrderInput,
)
from bitrex.domain.errors import ValidationError
from bitrex.domain.money import parse_decimal
from bitrex.domain.orders import OrderStatus
from bitrex.domain.positions import PositionStatus
from bitrex.presentation.dependencies import ActiveAuth, CurrentAuth, ServiceBundle, Uow
from bitrex.presentation.idempotency import build_idempotency, remember, replay
from bitrex.presentation.mappers import (
    fill_schema,
    order_schema,
    pagination_schema,
    position_schema,
)
from bitrex.presentation.middleware import StrictQueryRoute
from bitrex.presentation.schemas.common import PaginatedResponse
from bitrex.presentation.schemas.trading import (
    ClosePositionRequestSchema,
    ClosePositionResultSchema,
    CreateOrderRequestSchema,
    FillSchema,
    OrderSchema,
    PositionSchema,
)

router = APIRouter(route_class=StrictQueryRoute, tags=["trading"])

IdempotencyHeader = Annotated[str | None, Header(alias="Idempotency-Key")]


def _protective_input(
    payload: object,
) -> ProtectiveOrderInput | None:
    if payload is None:
        return None
    from bitrex.presentation.schemas.trading import ProtectiveOrderInputSchema

    if not isinstance(payload, ProtectiveOrderInputSchema):  # pragma: no cover - defensive
        raise ValidationError("takeProfit/stopLoss are invalid.")
    return ProtectiveOrderInput(
        trigger_price=parse_decimal(payload.trigger_price, field="triggerPrice"),
        trigger_by=payload.trigger_by,
        price=parse_decimal(payload.price, field="price") if payload.price is not None else None,
        quantity=(
            parse_decimal(payload.quantity, field="quantity")
            if payload.quantity is not None
            else None
        ),
    )


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    body: CreateOrderRequestSchema,
    uow: Uow,
    services: ServiceBundle,
    auth: ActiveAuth,
    idempotency_key: IdempotencyHeader = None,
) -> Response:
    request = build_idempotency(
        header_value=idempotency_key,
        user_id=auth.user.id,
        route="POST /orders",
        body=body.model_dump(mode="json", by_alias=True),
    )
    stored = replay(request, services.idempotency, uow)
    if stored is not None:
        return stored

    command = PlaceOrderCommand(
        user_id=auth.user.id,
        client_order_id=body.client_order_id,
        instrument_id=body.instrument_id,
        order_type=body.type,
        side=body.side,
        quantity=parse_decimal(body.quantity, field="quantity"),
        price=parse_decimal(body.price, field="price") if body.price is not None else None,
        trigger_price=(
            parse_decimal(body.trigger_price, field="triggerPrice")
            if body.trigger_price is not None
            else None
        ),
        trigger_by=body.trigger_by,
        reduce_only=body.reduce_only,
        time_in_force=body.time_in_force,
        leverage=body.leverage,
        margin_mode=body.margin_mode,
        position_side=body.position_side,
        take_profit=_protective_input(body.take_profit),
        stop_loss=_protective_input(body.stop_loss),
    )
    result = services.trading.place_order(command)
    children = services.trading.protective_orders_for([result.order])
    payload = order_schema(result.order, children.get(result.order.id, [])).model_dump(
        mode="json", by_alias=True
    )

    remember(
        request=request,
        service=services.idempotency,
        status_code=status.HTTP_201_CREATED,
        payload=payload,
    )
    uow.commit()
    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content=payload,
    )


@router.get("/orders", response_model=PaginatedResponse[OrderSchema])
def list_orders(
    auth: CurrentAuth,
    services: ServiceBundle,
    status_filter: Annotated[list[OrderStatus] | None, Query(alias="status")] = None,
    instrument_id: Annotated[UUID | None, Query(alias="instrumentId")] = None,
    client_order_id: Annotated[str | None, Query(alias="clientOrderId")] = None,
    created_from: Annotated[datetime | None, Query(alias="from")] = None,
    created_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[OrderSchema]:
    page = services.trading.list_orders(
        user_id=auth.user.id,
        statuses=status_filter or [],
        instrument_id=instrument_id,
        client_order_id=client_order_id,
        created_from=created_from,
        created_to=created_to,
        cursor=cursor,
        limit=limit,
    )
    children = services.trading.protective_orders_for(page.items)
    return PaginatedResponse[OrderSchema](
        data=[order_schema(order, children.get(order.id, [])) for order in page.items],
        pagination=pagination_schema(page),
    )


@router.get("/orders/{order_id}", response_model=OrderSchema)
def get_order(order_id: UUID, auth: CurrentAuth, services: ServiceBundle) -> OrderSchema:
    order = services.trading.get_order(user_id=auth.user.id, order_id=order_id)
    children = services.trading.protective_orders_for([order])
    return order_schema(order, children.get(order.id, []))


@router.delete("/orders/{order_id}", response_model=OrderSchema)
def cancel_order(
    order_id: UUID, uow: Uow, services: ServiceBundle, auth: ActiveAuth
) -> OrderSchema:
    order = services.trading.cancel_order(user_id=auth.user.id, order_id=order_id)
    uow.commit()
    children = services.trading.protective_orders_for([order])
    return order_schema(order, children.get(order.id, []))


@router.get("/positions", response_model=PaginatedResponse[PositionSchema])
def list_positions(
    auth: CurrentAuth,
    services: ServiceBundle,
    status_filter: Annotated[list[PositionStatus] | None, Query(alias="status")] = None,
    instrument_id: Annotated[UUID | None, Query(alias="instrumentId")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[PositionSchema]:
    page = services.trading.list_positions(
        user_id=auth.user.id,
        statuses=status_filter or [PositionStatus.OPEN],
        instrument_id=instrument_id,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[PositionSchema](
        data=[position_schema(item) for item in page.items],
        pagination=pagination_schema(page),
    )


@router.get("/positions/{position_id}", response_model=PositionSchema)
def get_position(position_id: UUID, auth: CurrentAuth, services: ServiceBundle) -> PositionSchema:
    return position_schema(
        services.trading.get_position(user_id=auth.user.id, position_id=position_id)
    )


@router.post("/positions/{position_id}/close")
def close_position(
    position_id: UUID,
    body: ClosePositionRequestSchema,
    uow: Uow,
    services: ServiceBundle,
    auth: ActiveAuth,
    idempotency_key: IdempotencyHeader = None,
) -> Response:
    request = build_idempotency(
        header_value=idempotency_key,
        user_id=auth.user.id,
        route=f"POST /positions/{position_id}/close",
        body=body.model_dump(mode="json", by_alias=True),
    )
    stored = replay(request, services.idempotency, uow)
    if stored is not None:
        return stored

    result = services.trading.close_position(
        ClosePositionCommand(user_id=auth.user.id, position_id=position_id, reason=body.reason)
    )
    position_payload = position_schema(services.trading.priced_position(result.position))
    payload = ClosePositionResultSchema(
        order=order_schema(result.order),
        position=position_payload,
        fill=fill_schema(result.fill) if result.fill is not None else None,
    ).model_dump(mode="json", by_alias=True)

    remember(
        request=request,
        service=services.idempotency,
        status_code=status.HTTP_200_OK,
        payload=payload,
    )
    uow.commit()
    return JSONResponse(status_code=status.HTTP_200_OK, content=payload)


@router.get("/trades", response_model=PaginatedResponse[FillSchema])
def list_trades(
    auth: CurrentAuth,
    services: ServiceBundle,
    order_id: Annotated[UUID | None, Query(alias="orderId")] = None,
    position_id: Annotated[UUID | None, Query(alias="positionId")] = None,
    instrument_id: Annotated[UUID | None, Query(alias="instrumentId")] = None,
    executed_from: Annotated[datetime | None, Query(alias="from")] = None,
    executed_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> PaginatedResponse[FillSchema]:
    page = services.trading.list_trades(
        user_id=auth.user.id,
        order_id=order_id,
        position_id=position_id,
        instrument_id=instrument_id,
        executed_from=executed_from,
        executed_to=executed_to,
        cursor=cursor,
        limit=limit,
    )
    return PaginatedResponse[FillSchema](
        data=[fill_schema(fill) for fill in page.items],
        pagination=pagination_schema(page),
    )
