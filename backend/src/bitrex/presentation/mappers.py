"""Domain/application → wire schema mapping.

Presentation owns the wire shape. Nothing here computes financial values: priced positions and
balances arrive already calculated by the application layer.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from bitrex.application.dto import (
    AdminFillRow,
    AdminOrderRow,
    AdminPositionRow,
    AdminUserDetail,
    AdminUserSummary,
    BalanceSnapshot,
    PricedPosition,
    TradeStats,
)
from bitrex.application.pagination import Page
from bitrex.domain.accounts import Account
from bitrex.domain.events import DomainEvent
from bitrex.domain.fills import Fill
from bitrex.domain.identity import User, UserStatus
from bitrex.domain.instruments import Instrument, MarginMode
from bitrex.domain.ledger import LedgerEntry
from bitrex.domain.market import MarketStatusInfo, Quote, TriggerBy
from bitrex.domain.money import ZERO
from bitrex.domain.operations import AdminAction, ErrorLogEntry, FeatureFlag
from bitrex.domain.orders import Order
from bitrex.domain.positions import Position
from bitrex.domain.subscriptions import Plan
from bitrex.presentation.schemas.account import AccountSchema, BalanceSchema, LedgerEntrySchema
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
    TradeStatsSchema,
    TradeStatsWindowSchema,
)
from bitrex.presentation.schemas.billing import PlanFeatureSchema, PlanSchema
from bitrex.presentation.schemas.common import PaginationSchema
from bitrex.presentation.schemas.market import (
    InstrumentSchema,
    MarketPriceSchema,
    MarketStatusSchema,
)
from bitrex.presentation.schemas.trading import (
    FillSchema,
    OrderSchema,
    PositionSchema,
    ProtectiveOrderConfigSchema,
)
from bitrex.presentation.schemas.user import UserSchema


def user_schema(user: User) -> UserSchema:
    return UserSchema(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        status=user.status,
        roles=list(user.roles),
        created_at=user.created_at,
        last_active_at=user.last_active_at,
    )


def account_schema(account: Account) -> AccountSchema:
    return AccountSchema(
        id=account.id,
        user_id=account.user_id,
        status=account.status,
        settlement_asset=account.settlement_asset,
        created_at=account.created_at,
    )


def balance_schema(balance: BalanceSnapshot) -> BalanceSchema:
    return BalanceSchema(
        settlement_asset=balance.settlement_asset,
        collateral_balance=balance.collateral_balance,
        reserved_margin=balance.reserved_margin,
        unrealized_pnl=balance.unrealized_pnl,
        equity=balance.equity,
        free_margin=balance.free_margin,
        realized_pnl_total=balance.realized_pnl_total,
        as_of=balance.as_of,
        price_source=balance.price_source,
    )


def ledger_entry_schema(entry: LedgerEntry) -> LedgerEntrySchema:
    return LedgerEntrySchema(
        id=entry.id,
        transaction_id=entry.transaction_id,
        account_type=entry.account_type,
        entry_type=entry.entry_type,
        amount=entry.amount,
        asset=entry.asset,
        reference_type=entry.reference_type,
        reference_id=entry.reference_id,
        description=entry.description,
        posted_at=entry.posted_at,
    )


def order_schema(order: Order, children: Sequence[Order] = ()) -> OrderSchema:
    take_profit = None
    stop_loss = None
    for child in children:
        if child.parent_order_id != order.id:
            continue
        config = ProtectiveOrderConfigSchema(
            trigger_price=child.trigger_price or Decimal(0),
            trigger_by=child.trigger_by or order.trigger_by or TriggerBy.MARK_PRICE,
            price=child.price,
            quantity=child.quantity,
            is_active=not child.is_terminal,
            resulting_order_id=child.id if child.status.value == "FILLED" else None,
        )
        if child.type.value.startswith("TAKE_PROFIT"):
            take_profit = config
        elif child.type.value.startswith("STOP"):
            stop_loss = config

    return OrderSchema(
        id=order.id,
        client_order_id=order.client_order_id,
        instrument_id=order.instrument_id,
        symbol=order.symbol,
        type=order.type,
        side=order.side,
        position_side=order.position_side,
        status=order.status,
        price=order.price,
        trigger_price=order.trigger_price,
        trigger_by=order.trigger_by,
        quantity=order.quantity,
        filled_quantity=order.filled_quantity,
        average_fill_price=order.average_fill_price,
        reduce_only=order.reduce_only,
        time_in_force=order.time_in_force,
        leverage=order.leverage,
        margin_mode=MarginMode(order.margin_mode) if order.margin_mode else None,
        take_profit=take_profit,
        stop_loss=stop_loss,
        rejection_reason=order.rejection_reason,
        created_at=order.created_at,
        updated_at=order.updated_at,
        canceled_at=order.canceled_at,
        filled_at=order.filled_at,
        version=order.version,
    )


def position_schema(priced: PricedPosition) -> PositionSchema:
    position = priced.position
    return PositionSchema(
        id=position.id,
        instrument_id=position.instrument_id,
        symbol=position.symbol,
        side=position.side,
        status=position.status,
        quantity=position.quantity,
        entry_price=position.entry_price,
        mark_price=priced.mark_price,
        notional=priced.notional,
        leverage=position.leverage,
        margin_mode=MarginMode(position.margin_mode),
        isolated_margin=position.isolated_margin,
        liquidation_price=position.liquidation_price,
        unrealized_pnl=priced.unrealized_pnl,
        realized_pnl=position.realized_pnl,
        maintenance_margin=priced.maintenance_margin,
        opened_at=position.opened_at,
        updated_at=position.updated_at,
        closed_at=position.closed_at,
        version=position.version,
    )


def plain_position_schema(position: Position) -> PositionSchema:
    return position_schema(
        PricedPosition(
            position=position,
            mark_price=None,
            unrealized_pnl=ZERO,
            notional=ZERO,
            maintenance_margin=ZERO,
        )
    )


def fill_schema(fill: Fill) -> FillSchema:
    return FillSchema(
        id=fill.id,
        order_id=fill.order_id,
        position_id=fill.position_id,
        instrument_id=fill.instrument_id,
        symbol=fill.symbol,
        side=fill.side,
        price=fill.price,
        quantity=fill.quantity,
        notional=fill.notional,
        fee=fill.fee,
        fee_asset=fill.fee_asset,
        fee_rate=fill.fee_rate,
        liquidity_role=fill.liquidity_role,
        realized_pnl=fill.realized_pnl,
        executed_at=fill.executed_at,
    )


def event_schema(event: DomainEvent) -> AdminEventSchema:
    return AdminEventSchema(
        event_id=event.event_id,
        event_type=event.event_type,
        schema_version=event.schema_version,
        aggregate_type=event.aggregate_type,
        aggregate_id=str(event.aggregate_id),
        aggregate_version=event.aggregate_version,
        sequence=event.sequence,
        user_id=event.user_id,
        occurred_at=event.occurred_at,
        recorded_at=event.recorded_at or event.occurred_at,
        correlation_id=str(event.correlation_id) if event.correlation_id else None,
        causation_id=event.causation_id,
        payload=event.payload,
    )


def admin_order_schema(row: AdminOrderRow) -> AdminOrderSchema:
    base = order_schema(row.order)
    return AdminOrderSchema(
        **base.model_dump(), user_id=row.order.user_id, user_email=row.user_email
    )


def admin_fill_schema(row: AdminFillRow) -> AdminFillSchema:
    base = fill_schema(row.fill)
    return AdminFillSchema(**base.model_dump(), user_id=row.fill.user_id, user_email=row.user_email)


def admin_position_schema(row: AdminPositionRow) -> AdminPositionSchema:
    base = position_schema(row.priced)
    return AdminPositionSchema(
        **base.model_dump(),
        user_id=row.priced.position.user_id,
        user_status=UserStatus(row.user_status),
    )


def admin_user_summary_schema(summary: AdminUserSummary) -> AdminUserSummarySchema:
    return AdminUserSummarySchema(
        **user_schema(summary.user).model_dump(),
        balance=balance_schema(summary.balance) if summary.balance else None,
        open_position_count=summary.open_position_count,
        open_order_count=summary.open_order_count,
        last_activity_at=summary.user.last_active_at,
        blocked_at=summary.user.blocked_at,
        blocked_reason=summary.user.blocked_reason,
    )


def admin_user_detail_schema(detail: AdminUserDetail) -> AdminUserDetailSchema:
    summary = admin_user_summary_schema(detail.summary)
    return AdminUserDetailSchema(
        **summary.model_dump(),
        positions=[position_schema(priced) for priced in detail.positions],
        recent_orders=[order_schema(order) for order in detail.recent_orders],
    )


def flag_schema(flag: FeatureFlag) -> AdminFeatureFlagSchema:
    return AdminFeatureFlagSchema(
        key=flag.key,
        description=flag.description,
        enabled=flag.enabled,
        default_enabled=flag.default_enabled,
        updated_at=flag.updated_at,
        updated_by=str(flag.updated_by) if flag.updated_by else None,
    )


def admin_action_schema(action: AdminAction) -> AdminActionSchema:
    return AdminActionSchema(
        id=action.id,
        actor_user_id=action.actor_user_id or UUID(int=0),
        actor_email=action.actor_email or "",
        action=action.action,
        target_type=action.target_type,
        target_id=str(action.target_id) if action.target_id else None,
        outcome=action.outcome,
        reason=action.reason,
        correlation_id=str(action.correlation_id) if action.correlation_id else None,
        metadata=action.metadata,
        occurred_at=action.occurred_at,
        recorded_at=action.recorded_at,
    )


def error_log_schema(entry: ErrorLogEntry) -> AdminErrorSchema:
    return AdminErrorSchema(
        id=entry.id,
        severity=entry.severity,
        message=entry.message,
        error_code=entry.error_code,
        request_id=entry.request_id,
        correlation_id=entry.correlation_id,
        user_id=entry.user_id,
        occurred_at=entry.occurred_at,
        metadata=entry.metadata,
    )


def trade_stats_schema(stats: TradeStats) -> TradeStatsSchema:
    return TradeStatsSchema(
        window=TradeStatsWindowSchema(from_=stats.window_from, to=stats.window_to),
        total_volume=stats.total_volume,
        total_fills=stats.total_fills,
        total_fees=stats.total_fees,
        active_users=stats.active_users,
        open_positions=stats.open_positions,
        open_order_count=stats.open_orders,
    )


def instrument_schema(instrument: Instrument) -> InstrumentSchema:
    return InstrumentSchema(
        id=instrument.id,
        symbol=instrument.symbol,
        base_asset=instrument.base_asset,
        quote_asset=instrument.quote_asset,
        contract_type=instrument.contract_type,
        status=instrument.status,
        price_tick_size=instrument.price_tick_size,
        quantity_step_size=instrument.quantity_step_size,
        min_quantity=instrument.min_quantity,
        min_notional=instrument.min_notional,
        max_leverage=instrument.max_leverage,
        contract_multiplier=instrument.contract_multiplier,
        margin_mode_support=list(instrument.margin_mode_support),
        launch_at=instrument.launch_at,
    )


def market_price_schema(quote: Quote) -> MarketPriceSchema:
    return MarketPriceSchema(
        instrument_id=quote.instrument_id,
        symbol=quote.symbol,
        last_price=quote.last_price,
        mark_price=quote.mark_price,
        price_source=quote.price_source,
        updated_at=quote.updated_at,
        is_stale=quote.is_stale,
    )


def market_status_schema(status: MarketStatusInfo) -> MarketStatusSchema:
    return MarketStatusSchema(
        status=status.status,
        provider=status.provider,
        last_update_at=status.last_update_at,
        trading_enabled=status.trading_enabled,
    )


def plan_schema(plan: Plan) -> PlanSchema:
    return PlanSchema(
        id=plan.id,
        code=plan.code,
        name=plan.name,
        description=plan.description,
        features=[
            PlanFeatureSchema(
                feature_key=feature.feature_key,
                limit_value=feature.limit_value,
                limit_unit=feature.limit_unit,
            )
            for feature in plan.features
        ],
        is_default=plan.is_default,
    )


def pagination_schema[T](page: Page[T]) -> PaginationSchema:
    """Pagination metadata for a ``{ data, pagination }`` envelope."""

    return PaginationSchema(limit=page.limit, has_more=page.has_more, next_cursor=page.next_cursor)


def fixed_pagination(count: int) -> PaginationSchema:
    """Pagination metadata for a bounded collection (no cursor, never more pages)."""

    return PaginationSchema(limit=count, has_more=False, next_cursor=None)
