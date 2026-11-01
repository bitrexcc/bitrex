"""Trading use cases: place, cancel, close, and the deterministic simulation engine.

Model (documented proposed defaults; see ``backend/change-requests/2026-10-31-financial-policies.md``):

* One-way / net position per user+instrument; an opposite-side order reduces or closes it (ADR-0008).
* Isolated margin only; ``ISOLATED`` is the sole supported ``marginMode`` today (ADR-0009).
* Linear contracts, quantity in base units, multiplier 1 (ADR-0010).
* One price snapshot per evaluation; mark price preferred, last price as the documented fallback
  (ADR-0011).
* Market orders execute at the snapshot price with configured adverse slippage; a resting limit order
  executes at its own limit price with maker fees.
* Fees are posted to the ledger at fill time; realized PnL is realized against the simulated
  counterparty account; unrealized PnL is never a ledger entry.

Every mutation happens inside the caller's unit of work; the engine runs each unit of work as its own
transaction so one failing order cannot roll back unrelated users' state.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from bitrex.application import limits, validation
from bitrex.application.commands import (
    ClosePositionCommand,
    PlaceOrderCommand,
    ProtectiveOrderInput,
)
from bitrex.application.config import AppConfig
from bitrex.application.dto import ClosePositionResult, ExecutionResult, PricedPosition
from bitrex.application.pagination import (
    Page,
    build_page,
    decode_time_cursor,
    encode_time_cursor,
    validate_limit,
)
from bitrex.application.ports.clock import IClock, IIdGenerator
from bitrex.application.ports.entitlements import IEntitlementService
from bitrex.application.ports.market_data import IMarketDataProvider
from bitrex.application.ports.repositories import (
    FillFilter,
    IUnitOfWork,
    OrderFilter,
    PositionFilter,
)
from bitrex.application.ports.security import IRateLimiter
from bitrex.application.services.account_service import AccountService
from bitrex.application.services.event_recorder import EventRecorder
from bitrex.application.services.ledger_service import LedgerService
from bitrex.domain.entitlements import ADVANCED_ORDER_TYPE_VALUES, FeatureKey
from bitrex.domain.errors import (
    AccountBlocked,
    DuplicateClientOrderId,
    FeatureNotAvailable,
    InsufficientMargin,
    MarketClosed,
    MarketDataStale,
    MarketDataUnavailable,
    NotFound,
    OrderNotCancelable,
    OrderWouldBeInvalid,
    PositionNotOpen,
    RateLimited,
    ValidationError,
)
from bitrex.domain.events import AggregateType, EventType
from bitrex.domain.fills import Fill, LiquidityRole
from bitrex.domain.identity import UserStatus
from bitrex.domain.instruments import Instrument, MarginMode
from bitrex.domain.ledger import LedgerReferenceType
from bitrex.domain.market import Quote
from bitrex.domain.money import ZERO, format_money, format_rate, quantize_money
from bitrex.domain.orders import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionSide,
    TimeInForce,
    is_marketable,
    trigger_condition_met,
)
from bitrex.domain.positions import Position, PositionStatus
from bitrex.domain.positions import PositionSide as PositionDirection

_BPS_DENOMINATOR = Decimal(10000)


def closing_side(side: PositionDirection) -> OrderSide:
    return OrderSide.SELL if side is PositionDirection.LONG else OrderSide.BUY


def opening_side(side: OrderSide) -> PositionDirection:
    return PositionDirection.LONG if side is OrderSide.BUY else PositionDirection.SHORT


class TradingService:
    def __init__(
        self,
        *,
        uow: IUnitOfWork,
        clock: IClock,
        ids: IIdGenerator,
        provider: IMarketDataProvider,
        entitlements: IEntitlementService,
        limiter: IRateLimiter,
        config: AppConfig,
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids
        self._provider = provider
        self._entitlements = entitlements
        self._limiter = limiter
        self._config = config
        self._ledger = LedgerService(uow, config)
        self._events = EventRecorder(uow, clock, ids)
        self._accounts = AccountService(uow=uow, clock=clock, provider=provider, config=config)

    # --- placement -------------------------------------------------------------------------

    def place_order(self, command: PlaceOrderCommand) -> ExecutionResult:
        user = self._uow.users.get(command.user_id)
        if user is None:
            raise NotFound("Unknown user.")
        if user.status is not UserStatus.ACTIVE:
            raise AccountBlocked()

        self._enforce_rate(user.id)

        if command.order_type.value in ADVANCED_ORDER_TYPE_VALUES:
            self._require_feature(user.id, FeatureKey.ADVANCED_ORDER_TYPES)

        if not self._config.trading_enabled:
            raise MarketClosed()

        instrument = self._uow.instruments.get(command.instrument_id)
        if instrument is None:
            raise NotFound("Unknown instrument.")
        if not instrument.is_tradable:
            raise MarketClosed()

        client_order_id = validation.validate_client_order_id(command.client_order_id)
        if self._uow.orders.get_by_client_order_id(user.id, client_order_id) is not None:
            raise DuplicateClientOrderId()

        self._validate_order_request(command, instrument)

        quote = self._quote_for(instrument)
        reference_price = self._require_price(quote, instrument)
        now = self._clock.now()

        position = self._uow.positions.find_open(user.id, instrument.id)
        reducing = position is not None and command.side is closing_side(position.side)
        self._validate_exposure(command, position, reducing)
        self._validate_protective_capacity(instrument, position, command)

        leverage = instrument.validate_leverage(command.leverage if not reducing else None)
        margin_mode = instrument.validate_margin_mode(command.margin_mode)
        price = instrument.normalize_price(command.price) if command.price is not None else None
        trigger_price = (
            instrument.normalize_price(command.trigger_price)
            if command.trigger_price is not None
            else None
        )

        expected_price = (
            price if price is not None else self._market_fill_price(command.side, quote)
        )
        required_margin = ZERO
        if not reducing:
            notional = instrument.notional(command.quantity, expected_price or reference_price)
            instrument.validate_notional(notional)
            required_margin = quantize_money(notional / Decimal(leverage))
            self._require_margin(user.id, required_margin)

        order = Order(
            id=self._ids.new_id(),
            user_id=user.id,
            instrument_id=instrument.id,
            symbol=instrument.symbol,
            type=command.order_type,
            side=command.side,
            position_side=command.position_side or PositionSide.BOTH,
            status=(
                OrderStatus.PENDING_TRIGGER if command.order_type.is_trigger else OrderStatus.OPEN
            ),
            quantity=command.quantity,
            filled_quantity=ZERO,
            reduce_only=command.reduce_only,
            time_in_force=command.time_in_force,
            price=price,
            trigger_price=trigger_price,
            trigger_by=command.trigger_by or self._config.default_trigger_by,
            client_order_id=client_order_id,
            leverage=leverage,
            margin_mode=margin_mode.value,
            average_fill_price=None,
            rejection_reason=None,
            created_at=now,
            updated_at=now,
            position_id=position.id if (position is not None and reducing) else None,
        )
        self._uow.orders.add(order)

        if required_margin > 0:
            self._ledger.reserve_margin(
                user.id,
                required_margin,
                now=now,
                reference_type=LedgerReferenceType.ORDER,
                reference_id=order.id,
                description=f"Margin reserved for {instrument.symbol} order",
                idempotency_key=f"margin-order:{order.id}",
            )
            order.reserved_margin = required_margin

        self._events.record(
            event_type=EventType.ORDER_CREATED,
            aggregate_type=AggregateType.ORDER,
            aggregate_id=order.id,
            user_id=user.id,
            payload={
                "symbol": order.symbol,
                "type": order.type.value,
                "side": order.side.value,
                "status": order.status.value,
                "quantity": format_money(order.quantity),
                "price": format_money(order.price) if order.price is not None else None,
                "triggerPrice": (
                    format_money(order.trigger_price) if order.trigger_price is not None else None
                ),
                "leverage": order.leverage,
            },
            correlation_id=command.correlation_id,
        )

        if command.order_type.is_trigger:
            self._create_protective_orders(order, command, position, now, command.correlation_id)
            return ExecutionResult(order=order, position=position, fill=None)

        if command.order_type.is_market:
            executed_position, fill = self._execute(
                order,
                instrument,
                self._market_fill_price(order.side, quote),
                LiquidityRole.TAKER,
                command.correlation_id,
            )
            return ExecutionResult(order=order, position=executed_position, fill=fill)

        # LIMIT: marketable orders execute immediately at their own limit price.
        if is_marketable(order, reference_price):
            executed_position, fill = self._execute(
                order,
                instrument,
                price or reference_price,
                LiquidityRole.TAKER,
                command.correlation_id,
            )
            return ExecutionResult(order=order, position=executed_position, fill=fill)

        self._uow.orders.save(order)
        return ExecutionResult(order=order, position=position, fill=None)

    # --- cancel ----------------------------------------------------------------------------

    def cancel_order(self, *, user_id: UUID, order_id: UUID) -> Order:
        order = self._uow.orders.get(order_id)
        if order is None or order.user_id != user_id:
            raise NotFound("Unknown order.")
        if order.status is OrderStatus.CANCELED:
            return order
        if order.is_terminal:
            raise OrderNotCancelable(f"An order in status {order.status.value} cannot be canceled.")

        now = self._clock.now()
        self._release_order_margin(order, now)
        order.cancel(now)
        self._uow.orders.save(order)
        self._events.record(
            event_type=EventType.ORDER_CANCELED,
            aggregate_type=AggregateType.ORDER,
            aggregate_id=order.id,
            user_id=user_id,
            payload={"symbol": order.symbol, "status": order.status.value},
        )
        return order

    # --- close -----------------------------------------------------------------------------

    def close_position(self, command: ClosePositionCommand) -> ClosePositionResult:
        user = self._uow.users.get(command.user_id)
        if user is None:
            raise NotFound("Unknown user.")
        if user.status is not UserStatus.ACTIVE:
            raise AccountBlocked()
        self._require_feature(user.id, FeatureKey.FULL_POSITION_CLOSE)

        position = self._uow.positions.get(command.position_id)
        if position is None or position.user_id != user.id:
            raise NotFound("Unknown position.")
        if position.status is not PositionStatus.OPEN:
            raise PositionNotOpen()

        instrument = self._uow.instruments.get(position.instrument_id)
        if instrument is None:
            raise NotFound("Unknown instrument.")
        quote = self._quote_for(instrument)
        self._require_price(quote, instrument)

        now = self._clock.now()
        order = Order(
            id=self._ids.new_id(),
            user_id=user.id,
            instrument_id=instrument.id,
            symbol=instrument.symbol,
            type=OrderType.MARKET,
            side=closing_side(position.side),
            position_side=PositionSide.BOTH,
            status=OrderStatus.OPEN,
            quantity=position.quantity,
            filled_quantity=ZERO,
            reduce_only=True,
            time_in_force=TimeInForce.GTC,
            price=None,
            trigger_price=None,
            trigger_by=None,
            client_order_id=None,
            leverage=position.leverage,
            margin_mode=position.margin_mode,
            average_fill_price=None,
            rejection_reason=None,
            created_at=now,
            updated_at=now,
            position_id=position.id,
        )
        self._uow.orders.add(order)
        self._events.record(
            event_type=EventType.ORDER_CREATED,
            aggregate_type=AggregateType.ORDER,
            aggregate_id=order.id,
            user_id=user.id,
            payload={
                "symbol": order.symbol,
                "type": order.type.value,
                "side": order.side.value,
                "status": order.status.value,
                "quantity": format_money(order.quantity),
                "reason": command.reason,
            },
            correlation_id=command.correlation_id,
        )

        executed, fill = self._execute(
            order,
            instrument,
            self._market_fill_price(order.side, quote),
            LiquidityRole.TAKER,
            command.correlation_id,
        )
        self._cancel_protective_orders(position.id, now, reason="position closed")
        return ClosePositionResult(order=order, position=executed or position, fill=fill)

    # --- queries ---------------------------------------------------------------------------

    def list_orders(
        self,
        *,
        user_id: UUID,
        statuses: Sequence[OrderStatus],
        instrument_id: UUID | None,
        client_order_id: str | None,
        created_from: datetime | None,
        created_to: datetime | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[Order]:
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"orders:{'|'.join(sorted(status.value for status in statuses))}:"
            f"{instrument_id}:{client_order_id}:{created_from}:{created_to}"
        )
        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None
        rows = self._uow.orders.list_orders(
            OrderFilter(
                user_id=user_id,
                statuses=tuple(statuses),
                instrument_id=instrument_id,
                client_order_id=client_order_id,
                created_from=created_from,
                created_to=created_to,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        return build_page(
            rows,
            limit=resolved_limit,
            cursor_of=lambda item: encode_time_cursor(
                item.created_at, item.id, fingerprint=fingerprint
            ),
        )

    def get_order(self, *, user_id: UUID, order_id: UUID) -> Order:
        order = self._uow.orders.get(order_id)
        if order is None or order.user_id != user_id:
            raise NotFound("Unknown order.")
        return order

    def list_positions(
        self,
        *,
        user_id: UUID | None,
        statuses: Sequence[PositionStatus],
        instrument_id: UUID | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[PricedPosition]:
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"positions:{user_id}:{'|'.join(sorted(status.value for status in statuses))}:"
            f"{instrument_id}"
        )
        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None
        rows = self._uow.positions.list_positions(
            PositionFilter(
                user_id=user_id,
                statuses=tuple(statuses),
                instrument_id=instrument_id,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        page = build_page(
            rows,
            limit=resolved_limit,
            cursor_of=lambda item: encode_time_cursor(
                item.updated_at, item.id, fingerprint=fingerprint
            ),
        )
        return Page(
            items=self._accounts.priced_positions(page.items),
            limit=page.limit,
            has_more=page.has_more,
            next_cursor=page.next_cursor,
        )

    def get_position(self, *, user_id: UUID, position_id: UUID) -> PricedPosition:
        position = self._uow.positions.get(position_id)
        if position is None or position.user_id != user_id:
            raise NotFound("Unknown position.")
        return self._accounts.priced_positions([position])[0]

    def priced_position(self, position: Position) -> PricedPosition:
        """Value a single position against the current price snapshot."""

        return self._accounts.priced_positions([position])[0]

    def list_trades(
        self,
        *,
        user_id: UUID | None,
        order_id: UUID | None,
        position_id: UUID | None,
        instrument_id: UUID | None,
        executed_from: datetime | None,
        executed_to: datetime | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[Fill]:
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"trades:{user_id}:{order_id}:{position_id}:{instrument_id}:"
            f"{executed_from}:{executed_to}"
        )
        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None
        rows = self._uow.fills.list_fills(
            FillFilter(
                user_id=user_id,
                instrument_id=instrument_id,
                order_id=order_id,
                position_id=position_id,
                executed_from=executed_from,
                executed_to=executed_to,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        return build_page(
            rows,
            limit=resolved_limit,
            cursor_of=lambda item: encode_time_cursor(
                item.executed_at, item.id, fingerprint=fingerprint
            ),
        )

    def protective_orders_for(self, orders: Sequence[Order]) -> dict[UUID, list[Order]]:
        parent_ids = [order.id for order in orders]
        if not parent_ids:
            return {}
        grouped: dict[UUID, list[Order]] = {}
        for child in self._uow.orders.list_children(parent_ids):
            if child.parent_order_id is not None:
                grouped.setdefault(child.parent_order_id, []).append(child)
        return grouped

    # --- simulation engine -----------------------------------------------------------------

    def process_market_tick(self) -> None:
        """Advance the simulation: triggers, resting limit fills, then liquidation checks.

        Deterministic for a given price snapshot and clock instant: the same inputs produce the same
        fills and ledger entries.
        """

        instruments = self._uow.instruments.list_tradable()
        if not instruments:
            return
        by_id = {instrument.id: instrument for instrument in instruments}
        snapshot = self._provider.snapshot(instruments)
        quotes = {quote.instrument_id: quote for quote in snapshot.quotes}
        now = self._clock.now()

        working = self._uow.orders.list_working()

        for order in working:
            instrument = by_id.get(order.instrument_id)
            quote = quotes.get(order.instrument_id)
            if instrument is None or quote is None:
                continue
            price = quote.reference_price
            if price is None or quote.is_stale:
                continue

            if (
                order.status is OrderStatus.PENDING_TRIGGER
                and order.trigger_price is not None
                and trigger_condition_met(order, price)
            ):
                self._trigger_order(order, instrument, quote, now)

        for order in working:
            if order.status not in {OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED}:
                continue
            instrument = by_id.get(order.instrument_id)
            quote = quotes.get(order.instrument_id)
            if instrument is None or quote is None:
                continue
            reference = quote.reference_price
            if reference is None or quote.is_stale:
                continue
            if is_marketable(order, reference):
                self._execute(
                    order, instrument, order.price or reference, LiquidityRole.MAKER, None
                )

        for position in self._uow.positions.list_open():
            instrument = by_id.get(position.instrument_id)
            quote = quotes.get(position.instrument_id)
            if instrument is None or quote is None:
                continue
            price = quote.reference_price
            if price is None or quote.is_stale:
                continue
            if position.is_liquidatable(price):
                self._liquidate(position, instrument, price, now)

    def _trigger_order(
        self, order: Order, instrument: Instrument, quote: Quote, now: datetime
    ) -> None:
        """Activate a triggered order and, for market types, execute it immediately."""

        event_type = (
            EventType.TAKE_PROFIT_TRIGGERED
            if order.type.is_take_profit
            else EventType.STOP_LOSS_TRIGGERED
        )
        order.activate_trigger(now)
        self._events.record(
            event_type=EventType.ORDER_TRIGGERED,
            aggregate_type=AggregateType.ORDER,
            aggregate_id=order.id,
            user_id=order.user_id,
            payload={
                "symbol": order.symbol,
                "type": order.type.value,
                "triggerPrice": format_money(order.trigger_price) if order.trigger_price else None,
            },
        )
        if order.type.is_take_profit or order.reduce_only:
            self._events.record(
                event_type=event_type,
                aggregate_type=AggregateType.POSITION,
                aggregate_id=order.position_id or order.id,
                user_id=order.user_id,
                payload={"orderId": str(order.id), "symbol": order.symbol},
            )

        if order.type.is_market:
            self._execute(
                order,
                instrument,
                self._market_fill_price(order.side, quote),
                LiquidityRole.TAKER,
                None,
            )
            return
        self._uow.orders.save(order)

    def _liquidate(
        self, position: Position, instrument: Instrument, price: Decimal, now: datetime
    ) -> None:
        """Fully liquidate an isolated position at the mark price (ADR-0015 proposed default)."""

        position.mark_liquidating(now)
        self._events.record(
            event_type=EventType.LIQUIDATION_TRIGGERED,
            aggregate_type=AggregateType.POSITION,
            aggregate_id=position.id,
            user_id=position.user_id,
            payload={"symbol": position.symbol, "markPrice": format_money(price)},
        )

        pnl = position.unrealized_pnl(price)
        released = position.isolated_margin
        notional = position.notional(price)
        penalty = quantize_money(notional * instrument.taker_fee_rate)

        order = Order(
            id=self._ids.new_id(),
            user_id=position.user_id,
            instrument_id=instrument.id,
            symbol=instrument.symbol,
            type=OrderType.MARKET,
            side=closing_side(position.side),
            position_side=PositionSide.BOTH,
            status=OrderStatus.FILLED,
            quantity=position.quantity,
            filled_quantity=position.quantity,
            reduce_only=True,
            time_in_force=TimeInForce.GTC,
            price=None,
            trigger_price=None,
            trigger_by=None,
            client_order_id=None,
            leverage=position.leverage,
            margin_mode=position.margin_mode,
            average_fill_price=price,
            rejection_reason=None,
            created_at=now,
            updated_at=now,
            filled_at=now,
            position_id=position.id,
        )
        self._uow.orders.add(order)

        fill = Fill(
            id=self._ids.new_id(),
            order_id=order.id,
            user_id=position.user_id,
            instrument_id=instrument.id,
            symbol=instrument.symbol,
            position_id=position.id,
            side=order.side,
            price=price,
            quantity=position.quantity,
            notional=notional,
            fee=penalty,
            fee_asset=self._config.settlement_asset,
            fee_rate=instrument.taker_fee_rate,
            liquidity_role=LiquidityRole.TAKER,
            realized_pnl=pnl,
            executed_at=now,
        )
        self._uow.fills.add(fill)

        self._ledger.post_liquidation(
            position.user_id,
            released_margin=released,
            pnl=pnl,
            penalty=penalty,
            now=now,
            position_id=position.id,
            idempotency_key=f"liquidation:{position.id}",
        )

        position.realized_pnl = quantize_money(position.realized_pnl + pnl)
        position.mark_liquidated(now)
        self._uow.positions.save(position)
        self._cancel_protective_orders(position.id, now, reason="position liquidated")

        self._events.record(
            event_type=EventType.POSITION_LIQUIDATED,
            aggregate_type=AggregateType.POSITION,
            aggregate_id=position.id,
            user_id=position.user_id,
            payload={
                "symbol": position.symbol,
                "quantity": format_money(fill.quantity),
                "price": format_money(price),
                "realizedPnl": format_money(pnl),
                "penalty": format_money(penalty),
            },
        )
        self._events.record(
            event_type=EventType.LIQUIDATION_ADJUSTMENT,
            aggregate_type=AggregateType.ACCOUNT,
            aggregate_id=position.user_id,
            user_id=position.user_id,
            payload={
                "positionId": str(position.id),
                "releasedMargin": format_money(released),
                "realizedPnl": format_money(pnl),
                "penalty": format_money(penalty),
            },
        )

    # --- execution -------------------------------------------------------------------------

    def _execute(
        self,
        order: Order,
        instrument: Instrument,
        fill_price: Decimal,
        role: LiquidityRole,
        correlation_id: UUID | None,
    ) -> tuple[Position | None, Fill | None]:
        """Execute the order's remaining quantity at ``fill_price``.

        Returns the affected position (if any) and the created fill.
        """

        quantity = order.remaining
        if quantity <= 0:
            return None, None

        price = instrument.normalize_price(fill_price)
        notional = quantize_money(instrument.notional(quantity, price))
        now = self._clock.now()
        position = self._uow.positions.find_open(order.user_id, instrument.id)
        reducing = position is not None and order.side is closing_side(position.side)

        fill_id = self._ids.new_id()
        fee_rate = (
            instrument.maker_fee_rate if role is LiquidityRole.MAKER else instrument.taker_fee_rate
        )
        fee = quantize_money(notional * fee_rate)

        realized_pnl: Decimal | None = None
        affected: Position | None = position

        if reducing and position is not None:
            if quantity > position.quantity:
                raise OrderWouldBeInvalid("The order would over-reduce the open position.")
            released = (
                position.isolated_margin
                if quantity == position.quantity
                else quantize_money(position.isolated_margin * quantity / position.quantity)
            )
            realized_pnl = position.reduce_exposure(quantity, price, released, now)
            self._ledger.release_margin(
                order.user_id,
                released,
                now=now,
                reference_type=LedgerReferenceType.TRADE,
                reference_id=fill_id,
                description=f"Margin released on {instrument.symbol}",
                idempotency_key=f"margin-release:{fill_id}",
            )
            self._ledger.realize_pnl(
                order.user_id,
                realized_pnl,
                now=now,
                reference_type=LedgerReferenceType.TRADE,
                reference_id=fill_id,
                idempotency_key=f"realized-pnl:{fill_id}",
            )
            self._events.record(
                event_type=(
                    EventType.POSITION_CLOSED
                    if position.status is PositionStatus.CLOSED
                    else EventType.POSITION_REDUCED
                ),
                aggregate_type=AggregateType.POSITION,
                aggregate_id=position.id,
                user_id=order.user_id,
                payload={
                    "symbol": position.symbol,
                    "quantity": format_money(quantity),
                    "exitPrice": format_money(price),
                    "realizedPnl": format_money(realized_pnl),
                },
                correlation_id=correlation_id,
            )
        else:
            required = quantize_money(notional / Decimal(order.leverage or 1))
            self._adjust_reservation(order, required, fill_id, now)
            if position is None:
                position = Position(
                    id=self._ids.new_id(),
                    user_id=order.user_id,
                    instrument_id=instrument.id,
                    symbol=instrument.symbol,
                    side=opening_side(order.side),
                    status=PositionStatus.OPEN,
                    quantity=quantity,
                    entry_price=price,
                    leverage=order.leverage or 1,
                    margin_mode=order.margin_mode or MarginMode.ISOLATED.value,
                    isolated_margin=required,
                    liquidation_price=None,
                    realized_pnl=ZERO,
                    opened_at=now,
                    updated_at=now,
                    closed_at=None,
                    version=1,
                    maintenance_margin_rate=instrument.maintenance_margin_rate,
                    price_tick_size=instrument.price_tick_size,
                    quantity_step_size=instrument.quantity_step_size,
                    contract_multiplier=instrument.contract_multiplier,
                )
                position.liquidation_price = position.compute_liquidation_price()
                self._uow.positions.add(position)
                self._events.record(
                    event_type=EventType.POSITION_OPENED,
                    aggregate_type=AggregateType.POSITION,
                    aggregate_id=position.id,
                    user_id=order.user_id,
                    payload={
                        "symbol": position.symbol,
                        "side": position.side.value,
                        "quantity": format_money(quantity),
                        "entryPrice": format_money(price),
                        "leverage": position.leverage,
                        "margin": format_money(required),
                    },
                    correlation_id=correlation_id,
                )
            else:
                position.add_exposure(quantity, price, required, now)
                self._events.record(
                    event_type=EventType.POSITION_INCREASED,
                    aggregate_type=AggregateType.POSITION,
                    aggregate_id=position.id,
                    user_id=order.user_id,
                    payload={
                        "symbol": position.symbol,
                        "quantity": format_money(quantity),
                        "entryPrice": format_money(position.entry_price),
                    },
                    correlation_id=correlation_id,
                )
            affected = position

        order.apply_fill(quantity, price, now)
        self._uow.orders.save(order)

        fill = Fill(
            id=fill_id,
            order_id=order.id,
            user_id=order.user_id,
            instrument_id=instrument.id,
            symbol=instrument.symbol,
            position_id=affected.id if affected is not None else None,
            side=order.side,
            price=price,
            quantity=quantity,
            notional=notional,
            fee=fee,
            fee_asset=self._config.settlement_asset,
            fee_rate=fee_rate,
            liquidity_role=role,
            realized_pnl=realized_pnl,
            executed_at=now,
        )
        self._uow.fills.add(fill)

        self._ledger.charge_fee(
            order.user_id,
            fee,
            now=now,
            reference_type=LedgerReferenceType.TRADE,
            reference_id=fill.id,
            idempotency_key=f"fee:{fill.id}",
        )
        self._events.record(
            event_type=EventType.FEE_CHARGED,
            aggregate_type=AggregateType.ACCOUNT,
            aggregate_id=order.user_id,
            user_id=order.user_id,
            payload={
                "fee": format_money(fee),
                "feeRate": format_rate(fee_rate),
                "symbol": instrument.symbol,
                "tradeId": str(fill.id),
            },
            correlation_id=correlation_id,
        )
        self._events.record(
            event_type=(
                EventType.ORDER_FILLED
                if order.status is OrderStatus.FILLED
                else EventType.ORDER_PARTIALLY_FILLED
            ),
            aggregate_type=AggregateType.ORDER,
            aggregate_id=order.id,
            user_id=order.user_id,
            payload={
                "symbol": order.symbol,
                "status": order.status.value,
                "filledQuantity": format_money(order.filled_quantity),
                "averageFillPrice": (
                    format_money(order.average_fill_price)
                    if order.average_fill_price is not None
                    else None
                ),
                "liquidityRole": role.value,
            },
            correlation_id=correlation_id,
        )

        # A newly opened position adopts any protective orders that were attached to the parent.
        if position is not None:
            self._link_protective_orders(order, position, now)
        return affected, fill

    def _adjust_reservation(
        self, order: Order, required: Decimal, fill_id: UUID, now: datetime
    ) -> None:
        """Top up or release the order's reservation so it matches the executed notional."""

        delta = quantize_money(required - order.reserved_margin)
        if delta > 0:
            self._require_margin(order.user_id, delta)
            self._ledger.reserve_margin(
                order.user_id,
                delta,
                now=now,
                reference_type=LedgerReferenceType.ORDER,
                reference_id=order.id,
                description=f"Additional margin for {order.symbol}",
                idempotency_key=f"margin-topup:{fill_id}",
            )
        elif delta < 0:
            self._ledger.release_margin(
                order.user_id,
                -delta,
                now=now,
                reference_type=LedgerReferenceType.ORDER,
                reference_id=order.id,
                description=f"Margin adjustment for {order.symbol}",
                idempotency_key=f"margin-adjust:{fill_id}",
            )
        order.reserved_margin = required

    # --- protective orders -----------------------------------------------------------------

    def _create_protective_orders(
        self,
        parent: Order,
        command: PlaceOrderCommand,
        position: Position | None,
        now: datetime,
        correlation_id: UUID | None,
    ) -> None:
        for config, is_take_profit in (
            (command.take_profit, True),
            (command.stop_loss, False),
        ):
            if config is None:
                continue
            self._create_protective_order(
                parent=parent,
                config=config,
                is_take_profit=is_take_profit,
                position=position,
                now=now,
                correlation_id=correlation_id,
            )

    def _create_protective_order(
        self,
        *,
        parent: Order,
        config: ProtectiveOrderInput,
        is_take_profit: bool,
        position: Position | None,
        now: datetime,
        correlation_id: UUID | None,
    ) -> None:
        if is_take_profit:
            order_type = (
                OrderType.TAKE_PROFIT_LIMIT
                if config.price is not None
                else OrderType.TAKE_PROFIT_MARKET
            )
        else:
            order_type = OrderType.STOP_LIMIT if config.price is not None else OrderType.STOP_MARKET

        child = Order(
            id=self._ids.new_id(),
            user_id=parent.user_id,
            instrument_id=parent.instrument_id,
            symbol=parent.symbol,
            type=order_type,
            side=parent.side.opposite,
            position_side=PositionSide.BOTH,
            status=OrderStatus.PENDING_TRIGGER,
            quantity=config.quantity or parent.quantity,
            filled_quantity=ZERO,
            reduce_only=True,
            time_in_force=TimeInForce.GTC,
            price=config.price,
            trigger_price=config.trigger_price,
            trigger_by=config.trigger_by or self._config.default_trigger_by,
            client_order_id=None,
            leverage=parent.leverage,
            margin_mode=parent.margin_mode,
            average_fill_price=None,
            rejection_reason=None,
            created_at=now,
            updated_at=now,
            parent_order_id=parent.id,
            position_id=position.id if position is not None else None,
        )
        self._uow.orders.add(child)
        self._events.record(
            event_type=EventType.ORDER_CREATED,
            aggregate_type=AggregateType.ORDER,
            aggregate_id=child.id,
            user_id=parent.user_id,
            payload={
                "symbol": child.symbol,
                "type": child.type.value,
                "side": child.side.value,
                "status": child.status.value,
                "quantity": format_money(child.quantity),
                "triggerPrice": format_money(child.trigger_price) if child.trigger_price else None,
                "parentOrderId": str(parent.id),
            },
            correlation_id=correlation_id,
        )

    def _link_protective_orders(self, parent: Order, position: Position, now: datetime) -> None:
        for child in self._uow.orders.list_children([parent.id]):
            if child.position_id is None and not child.is_terminal:
                child.position_id = position.id
                child.updated_at = now
                self._uow.orders.save(child)

    def _cancel_protective_orders(self, position_id: UUID, now: datetime, *, reason: str) -> None:
        for order in self._uow.orders.list_for_position(position_id):
            if order.is_terminal or not order.reduce_only:
                continue
            self._release_order_margin(order, now)
            order.cancel(now)
            self._uow.orders.save(order)
            self._events.record(
                event_type=EventType.ORDER_CANCELED,
                aggregate_type=AggregateType.ORDER,
                aggregate_id=order.id,
                user_id=order.user_id,
                payload={"symbol": order.symbol, "status": order.status.value, "reason": reason},
            )

    def _release_order_margin(self, order: Order, now: datetime) -> None:
        if order.reserved_margin <= 0:
            order.reserved_margin = ZERO
            return
        self._ledger.release_margin(
            order.user_id,
            order.reserved_margin,
            now=now,
            reference_type=LedgerReferenceType.ORDER,
            reference_id=order.id,
            description=f"Margin released for canceled {order.symbol} order",
            idempotency_key=f"margin-cancel:{order.id}",
        )
        order.reserved_margin = ZERO

    # --- validation helpers ----------------------------------------------------------------

    def _validate_order_request(self, command: PlaceOrderCommand, instrument: Instrument) -> None:
        if command.order_type.requires_price and command.price is None:
            raise ValidationError("price is required for this order type.")
        if not command.order_type.requires_price and command.price is not None:
            raise ValidationError("price is not accepted for this order type.")
        if command.order_type.is_trigger and command.trigger_price is None:
            raise ValidationError("triggerPrice is required for this order type.")
        if not command.order_type.is_trigger and command.trigger_price is not None:
            raise ValidationError("triggerPrice is only accepted for stop/take-profit orders.")
        if command.position_side is not None and command.position_side is not PositionSide.BOTH:
            raise ValidationError(
                "Only one-way (positionSide=BOTH) positions are supported; LONG/SHORT is not."
            )

        instrument.validate_quantity(command.quantity)
        if command.price is not None:
            instrument.validate_price(command.price)
        if command.trigger_price is not None:
            instrument.validate_price(command.trigger_price)

        if command.reduce_only and command.leverage is not None:
            raise ValidationError("leverage is not accepted on a reduce-only order.")

    def _validate_exposure(
        self, command: PlaceOrderCommand, position: Position | None, reducing: bool
    ) -> None:
        if command.reduce_only and position is None:
            raise OrderWouldBeInvalid("There is no open position to reduce.")
        if reducing and position is not None and command.quantity > position.quantity:
            raise OrderWouldBeInvalid(
                "The quantity exceeds the open position size; partial close only."
            )

    def _validate_protective_capacity(
        self, instrument: Instrument, position: Position | None, command: PlaceOrderCommand
    ) -> None:
        for config in (command.take_profit, command.stop_loss):
            if config is None:
                continue
            instrument.validate_price(config.trigger_price)
            if config.price is not None:
                instrument.validate_price(config.price)
            if config.quantity is not None:
                instrument.validate_quantity(config.quantity)
                if position is not None and config.quantity > position.quantity:
                    raise ValidationError(
                        "A protective order quantity may not exceed the open position size."
                    )

    def _quote_for(self, instrument: Instrument) -> Quote:
        snapshot = self._provider.snapshot([instrument])
        for quote in snapshot.quotes:
            if quote.instrument_id == instrument.id:
                return quote
        raise MarketDataUnavailable(f"No price is available for {instrument.symbol}.")

    def _require_price(self, quote: Quote, instrument: Instrument) -> Decimal:
        if quote.is_stale:
            raise MarketDataStale(f"The price for {instrument.symbol} is stale.")
        price = quote.reference_price
        if price is None:
            raise MarketDataUnavailable(f"No usable price is available for {instrument.symbol}.")
        return price

    def _market_fill_price(self, side: OrderSide, quote: Quote) -> Decimal:
        price = quote.reference_price
        if price is None:
            raise MarketDataUnavailable(f"No usable price is available for {quote.symbol}.")
        slippage = self._config.slippage_bps / _BPS_DENOMINATOR
        adjusted = (
            price * (Decimal(1) + slippage)
            if side is OrderSide.BUY
            else price * (Decimal(1) - slippage)
        )
        return adjusted

    def _require_margin(self, user_id: UUID, required: Decimal) -> None:
        available = self._uow.ledger.balances(user_id, self._config.settlement_asset).collateral
        if required > available:
            raise InsufficientMargin(
                "Insufficient free margin for this order.",
                details=(),
            )

    def _require_feature(self, user_id: UUID, feature_key: str) -> None:
        decision = self._entitlements.check(user_id, feature_key)
        if not decision.allowed:
            raise FeatureNotAvailable(
                f"The feature '{feature_key}' is not available.",
                details=(),
            )

    def _enforce_rate(self, user_id: UUID) -> None:
        allowed, retry_after = self._limiter.check(
            key=f"orders:user:{user_id}",
            limit=limits.ORDER_LIMIT,
            window_seconds=limits.ORDER_WINDOW_SECONDS,
        )
        if not allowed:
            raise RateLimited(retry_after_seconds=retry_after)
