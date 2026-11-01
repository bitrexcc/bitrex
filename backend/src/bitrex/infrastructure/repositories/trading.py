"""SQLAlchemy repositories for instruments, orders, positions and fills."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from bitrex.application.ports.repositories import (
    FillFilter,
    OrderFilter,
    PositionFilter,
    SortKey,
    TradeStatsAggregate,
)
from bitrex.domain.fills import Fill, LiquidityRole
from bitrex.domain.instruments import (
    ContractType,
    Instrument,
    InstrumentStatus,
    MarginMode,
)
from bitrex.domain.market import TriggerBy
from bitrex.domain.orders import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
    PositionSide,
    TimeInForce,
)
from bitrex.domain.positions import Position, PositionStatus
from bitrex.domain.positions import PositionSide as PositionDirection
from bitrex.infrastructure.database.models import (
    FillModel,
    InstrumentModel,
    OrderModel,
    PositionModel,
)


def _to_instrument(model: InstrumentModel) -> Instrument:
    return Instrument(
        id=model.id,
        symbol=model.symbol,
        base_asset=model.base_asset,
        quote_asset=model.quote_asset,
        contract_type=ContractType(model.contract_type),
        status=InstrumentStatus(model.status),
        price_tick_size=model.price_tick_size,
        quantity_step_size=model.quantity_step_size,
        min_quantity=model.min_quantity,
        min_notional=model.min_notional,
        max_leverage=model.max_leverage,
        contract_multiplier=model.contract_multiplier,
        maintenance_margin_rate=model.maintenance_margin_rate,
        maker_fee_rate=model.maker_fee_rate,
        taker_fee_rate=model.taker_fee_rate,
        margin_mode_support=tuple(MarginMode(mode) for mode in model.margin_mode_support),
        launch_at=model.launch_at,
    )


def _to_order(model: OrderModel) -> Order:
    return Order(
        id=model.id,
        user_id=model.user_id,
        instrument_id=model.instrument_id,
        symbol="",
        type=OrderType(model.type),
        side=OrderSide(model.side),
        position_side=PositionSide(model.position_side),
        status=OrderStatus(model.status),
        quantity=model.quantity,
        filled_quantity=model.filled_quantity,
        reduce_only=model.reduce_only,
        time_in_force=TimeInForce(model.time_in_force),
        price=model.price,
        trigger_price=model.trigger_price,
        trigger_by=TriggerBy(model.trigger_by) if model.trigger_by else None,
        client_order_id=model.client_order_id,
        leverage=model.leverage,
        margin_mode=model.margin_mode,
        average_fill_price=model.average_fill_price,
        rejection_reason=model.rejection_reason,
        created_at=model.created_at,
        updated_at=model.updated_at,
        canceled_at=model.canceled_at,
        filled_at=model.filled_at,
        triggered_at=model.triggered_at,
        parent_order_id=model.parent_order_id,
        position_id=model.position_id,
        version=model.version,
        reserved_margin=model.reserved_margin,
    )


def _to_position(model: PositionModel) -> Position:
    return Position(
        id=model.id,
        user_id=model.user_id,
        instrument_id=model.instrument_id,
        symbol="",
        side=PositionDirection(model.side),
        status=PositionStatus(model.status),
        quantity=model.quantity,
        entry_price=model.entry_price,
        leverage=model.leverage,
        margin_mode=model.margin_mode,
        isolated_margin=model.isolated_margin,
        liquidation_price=model.liquidation_price,
        realized_pnl=model.realized_pnl,
        opened_at=model.opened_at,
        updated_at=model.updated_at,
        closed_at=model.closed_at,
        version=model.version,
        maintenance_margin_rate=model.maintenance_margin_rate,
        price_tick_size=model.price_tick_size,
        quantity_step_size=model.quantity_step_size,
        contract_multiplier=model.contract_multiplier,
    )


def _to_fill(model: FillModel) -> Fill:
    return Fill(
        id=model.id,
        order_id=model.order_id,
        user_id=model.user_id,
        instrument_id=model.instrument_id,
        symbol="",
        position_id=model.position_id,
        side=OrderSide(model.side),
        price=model.price,
        quantity=model.quantity,
        notional=model.notional,
        fee=model.fee,
        fee_asset=model.fee_asset,
        fee_rate=model.fee_rate,
        liquidity_role=LiquidityRole(model.liquidity_role),
        realized_pnl=model.realized_pnl,
        executed_at=model.executed_at,
        ledger_transaction_id=model.ledger_transaction_id,
    )


class SqlAlchemyInstrumentRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, instrument: Instrument) -> None:
        self._session.add(
            InstrumentModel(
                id=instrument.id,
                symbol=instrument.symbol,
                base_asset=instrument.base_asset,
                quote_asset=instrument.quote_asset,
                contract_type=instrument.contract_type.value,
                status=instrument.status.value,
                price_tick_size=instrument.price_tick_size,
                quantity_step_size=instrument.quantity_step_size,
                min_quantity=instrument.min_quantity,
                min_notional=instrument.min_notional,
                max_leverage=instrument.max_leverage,
                contract_multiplier=instrument.contract_multiplier,
                maintenance_margin_rate=instrument.maintenance_margin_rate,
                maker_fee_rate=instrument.maker_fee_rate,
                taker_fee_rate=instrument.taker_fee_rate,
                margin_mode_support=[mode.value for mode in instrument.margin_mode_support],
                launch_at=instrument.launch_at,
                created_at=instrument.launch_at or self._now(),
                updated_at=self._now(),
            )
        )
        self._session.flush()

    def get(self, instrument_id: UUID) -> Instrument | None:
        model = self._session.get(InstrumentModel, instrument_id)
        return _to_instrument(model) if model is not None else None

    def get_by_symbol(self, symbol: str) -> Instrument | None:
        model = self._session.scalar(
            select(InstrumentModel).where(InstrumentModel.symbol == symbol.upper())
        )
        return _to_instrument(model) if model is not None else None

    def list_instruments(
        self,
        *,
        statuses: tuple[InstrumentStatus, ...],
        q: str | None,
        after: tuple[str, UUID] | None,
        limit: int,
    ) -> list[Instrument]:
        statement = select(InstrumentModel)
        if statuses:
            statement = statement.where(
                InstrumentModel.status.in_([status.value for status in statuses])
            )
        if q:
            statement = statement.where(func.upper(InstrumentModel.symbol).like(f"{q.upper()}%"))
        if after is not None:
            statement = statement.where(
                or_(
                    InstrumentModel.symbol > after[0],
                    and_(InstrumentModel.symbol == after[0], InstrumentModel.id > after[1]),
                )
            )
        statement = statement.order_by(
            InstrumentModel.symbol.asc(), InstrumentModel.id.asc()
        ).limit(limit)
        return [_to_instrument(model) for model in self._session.scalars(statement).all()]

    def list_tradable(self) -> list[Instrument]:
        models = self._session.scalars(
            select(InstrumentModel)
            .where(InstrumentModel.status == InstrumentStatus.ACTIVE.value)
            .order_by(InstrumentModel.symbol.asc())
        ).all()
        return [_to_instrument(model) for model in models]

    @staticmethod
    def _now() -> datetime:
        from datetime import UTC

        return datetime.now(UTC)


class SqlAlchemyOrderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._symbols: dict[UUID, str] = {}

    def add(self, order: Order) -> None:
        self._session.add(
            OrderModel(
                id=order.id,
                user_id=order.user_id,
                instrument_id=order.instrument_id,
                client_order_id=order.client_order_id,
                parent_order_id=order.parent_order_id,
                position_id=order.position_id,
                type=order.type.value,
                side=order.side.value,
                position_side=order.position_side.value,
                status=order.status.value,
                price=order.price,
                trigger_price=order.trigger_price,
                trigger_by=order.trigger_by.value if order.trigger_by else None,
                quantity=order.quantity,
                filled_quantity=order.filled_quantity,
                average_fill_price=order.average_fill_price,
                reduce_only=order.reduce_only,
                time_in_force=order.time_in_force.value,
                leverage=order.leverage,
                margin_mode=order.margin_mode,
                rejection_reason=order.rejection_reason,
                reserved_margin=order.reserved_margin,
                created_at=order.created_at,
                updated_at=order.updated_at,
                triggered_at=order.triggered_at,
                canceled_at=order.canceled_at,
                filled_at=order.filled_at,
                version=order.version,
            )
        )
        self._session.flush()

    def get(self, order_id: UUID) -> Order | None:
        model = self._session.get(OrderModel, order_id)
        if model is None:
            return None
        return self._hydrate(model)

    def save(self, order: Order) -> None:
        model = self._session.get(OrderModel, order.id)
        if model is None:  # pragma: no cover - defensive
            raise LookupError("order disappeared between read and write")
        model.position_id = order.position_id
        model.status = order.status.value
        model.filled_quantity = order.filled_quantity
        model.average_fill_price = order.average_fill_price
        model.rejection_reason = order.rejection_reason
        model.reserved_margin = order.reserved_margin
        model.updated_at = order.updated_at
        model.triggered_at = order.triggered_at
        model.canceled_at = order.canceled_at
        model.filled_at = order.filled_at
        model.version = max(model.version, order.version)
        self._session.flush()

    def get_by_client_order_id(self, user_id: UUID, client_order_id: str) -> Order | None:
        model = self._session.scalar(
            select(OrderModel).where(
                OrderModel.user_id == user_id,
                OrderModel.client_order_id == client_order_id,
            )
        )
        return self._hydrate(model) if model is not None else None

    def list_orders(
        self, filters: OrderFilter, *, after: SortKey | None, limit: int
    ) -> list[Order]:
        statement = select(OrderModel)
        if filters.user_id is not None:
            statement = statement.where(OrderModel.user_id == filters.user_id)
        if filters.statuses:
            statement = statement.where(
                OrderModel.status.in_([status.value for status in filters.statuses])
            )
        if filters.instrument_id is not None:
            statement = statement.where(OrderModel.instrument_id == filters.instrument_id)
        if filters.types:
            statement = statement.where(
                OrderModel.type.in_([order_type.value for order_type in filters.types])
            )
        if filters.client_order_id is not None:
            statement = statement.where(OrderModel.client_order_id == filters.client_order_id)
        if filters.created_from is not None:
            statement = statement.where(OrderModel.created_at >= filters.created_from)
        if filters.created_to is not None:
            statement = statement.where(OrderModel.created_at < filters.created_to)
        if after is not None:
            statement = statement.where(
                or_(
                    OrderModel.created_at < after[0],
                    and_(OrderModel.created_at == after[0], OrderModel.id < after[1]),
                )
            )
        statement = statement.order_by(OrderModel.created_at.desc(), OrderModel.id.desc()).limit(
            limit
        )
        return [self._hydrate(model) for model in self._session.scalars(statement).all()]

    def list_working(self, *, instrument_id: UUID | None = None) -> list[Order]:
        statement = select(OrderModel).where(
            OrderModel.status.in_(
                [
                    OrderStatus.PENDING_TRIGGER.value,
                    OrderStatus.OPEN.value,
                    OrderStatus.PARTIALLY_FILLED.value,
                ]
            )
        )
        if instrument_id is not None:
            statement = statement.where(OrderModel.instrument_id == instrument_id)
        statement = statement.order_by(OrderModel.created_at.asc())
        return [self._hydrate(model) for model in self._session.scalars(statement).all()]

    def list_for_position(self, position_id: UUID) -> list[Order]:
        models = self._session.scalars(
            select(OrderModel).where(OrderModel.position_id == position_id)
        ).all()
        return [self._hydrate(model) for model in models]

    def list_children(self, parent_order_ids: Sequence[UUID]) -> list[Order]:
        if not parent_order_ids:
            return []
        models = self._session.scalars(
            select(OrderModel).where(OrderModel.parent_order_id.in_(list(parent_order_ids)))
        ).all()
        return [self._hydrate(model) for model in models]

    def count_working(self, *, user_id: UUID | None = None) -> int:
        statement = (
            select(func.count())
            .select_from(OrderModel)
            .where(
                OrderModel.status.in_(
                    [
                        OrderStatus.PENDING_TRIGGER.value,
                        OrderStatus.OPEN.value,
                        OrderStatus.PARTIALLY_FILLED.value,
                    ]
                )
            )
        )
        if user_id is not None:
            statement = statement.where(OrderModel.user_id == user_id)
        return int(self._session.scalar(statement) or 0)

    def _hydrate(self, model: OrderModel) -> Order:
        order = _to_order(model)
        symbol = self._symbols.get(model.instrument_id)
        if symbol is None:
            instrument = self._session.get(InstrumentModel, model.instrument_id)
            symbol = instrument.symbol if instrument is not None else ""
            self._symbols[model.instrument_id] = symbol
        order.symbol = symbol
        return order


class SqlAlchemyPositionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session
        self._symbols: dict[UUID, str] = {}

    def add(self, position: Position) -> None:
        self._session.add(
            PositionModel(
                id=position.id,
                user_id=position.user_id,
                instrument_id=position.instrument_id,
                side=position.side.value,
                status=position.status.value,
                quantity=position.quantity,
                entry_price=position.entry_price,
                leverage=position.leverage,
                margin_mode=position.margin_mode,
                isolated_margin=position.isolated_margin,
                liquidation_price=position.liquidation_price,
                realized_pnl=position.realized_pnl,
                maintenance_margin_rate=position.maintenance_margin_rate,
                price_tick_size=position.price_tick_size,
                quantity_step_size=position.quantity_step_size,
                contract_multiplier=position.contract_multiplier,
                opened_at=position.opened_at,
                updated_at=position.updated_at,
                closed_at=position.closed_at,
                version=position.version,
            )
        )
        self._session.flush()

    def get(self, position_id: UUID) -> Position | None:
        model = self._session.get(PositionModel, position_id)
        return self._hydrate(model) if model is not None else None

    def save(self, position: Position) -> None:
        model = self._session.get(PositionModel, position.id)
        if model is None:  # pragma: no cover - defensive
            raise LookupError("position disappeared between read and write")
        model.status = position.status.value
        model.quantity = position.quantity
        model.entry_price = position.entry_price
        model.isolated_margin = position.isolated_margin
        model.liquidation_price = position.liquidation_price
        model.realized_pnl = position.realized_pnl
        model.updated_at = position.updated_at
        model.closed_at = position.closed_at
        model.version = max(model.version, position.version)
        self._session.flush()

    def find_open(self, user_id: UUID, instrument_id: UUID) -> Position | None:
        model = self._session.scalar(
            select(PositionModel).where(
                PositionModel.user_id == user_id,
                PositionModel.instrument_id == instrument_id,
                PositionModel.status.in_(["OPEN", "LIQUIDATING"]),
            )
        )
        return self._hydrate(model) if model is not None else None

    def list_positions(
        self, filters: PositionFilter, *, after: SortKey | None, limit: int
    ) -> list[Position]:
        statement = select(PositionModel)
        if filters.user_id is not None:
            statement = statement.where(PositionModel.user_id == filters.user_id)
        if filters.statuses:
            statement = statement.where(
                PositionModel.status.in_([status.value for status in filters.statuses])
            )
        if filters.instrument_id is not None:
            statement = statement.where(PositionModel.instrument_id == filters.instrument_id)
        if after is not None:
            statement = statement.where(
                or_(
                    PositionModel.updated_at < after[0],
                    and_(PositionModel.updated_at == after[0], PositionModel.id < after[1]),
                )
            )
        statement = statement.order_by(
            PositionModel.updated_at.desc(), PositionModel.id.desc()
        ).limit(limit)
        return [self._hydrate(model) for model in self._session.scalars(statement).all()]

    def list_open(self) -> list[Position]:
        models = self._session.scalars(
            select(PositionModel).where(PositionModel.status.in_(["OPEN", "LIQUIDATING"]))
        ).all()
        return [self._hydrate(model) for model in models]

    def list_open_for_user(self, user_id: UUID, limit: int = 50) -> list[Position]:
        models = self._session.scalars(
            select(PositionModel)
            .where(
                PositionModel.user_id == user_id,
                PositionModel.status.in_(["OPEN", "LIQUIDATING"]),
            )
            .order_by(PositionModel.updated_at.desc())
            .limit(limit)
        ).all()
        return [self._hydrate(model) for model in models]

    def count_open(self, *, user_id: UUID | None = None) -> int:
        statement = (
            select(func.count())
            .select_from(PositionModel)
            .where(PositionModel.status.in_(["OPEN", "LIQUIDATING"]))
        )
        if user_id is not None:
            statement = statement.where(PositionModel.user_id == user_id)
        return int(self._session.scalar(statement) or 0)

    def _hydrate(self, model: PositionModel) -> Position:
        position = _to_position(model)
        symbol = self._symbols.get(model.instrument_id)
        if symbol is None:
            instrument = self._session.get(InstrumentModel, model.instrument_id)
            symbol = instrument.symbol if instrument is not None else ""
            self._symbols[model.instrument_id] = symbol
        position.symbol = symbol
        return position


class SqlAlchemyFillRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, fill: Fill) -> None:
        self._session.add(
            FillModel(
                id=fill.id,
                order_id=fill.order_id,
                user_id=fill.user_id,
                instrument_id=fill.instrument_id,
                position_id=fill.position_id,
                side=fill.side.value,
                price=fill.price,
                quantity=fill.quantity,
                notional=fill.notional,
                fee=fill.fee,
                fee_asset=fill.fee_asset,
                fee_rate=fill.fee_rate,
                liquidity_role=fill.liquidity_role.value,
                realized_pnl=fill.realized_pnl,
                ledger_transaction_id=fill.ledger_transaction_id,
                executed_at=fill.executed_at,
                created_at=fill.executed_at,
            )
        )
        self._session.flush()

    def list_fills(self, filters: FillFilter, *, after: SortKey | None, limit: int) -> list[Fill]:
        statement = select(FillModel)
        if filters.user_id is not None:
            statement = statement.where(FillModel.user_id == filters.user_id)
        if filters.instrument_id is not None:
            statement = statement.where(FillModel.instrument_id == filters.instrument_id)
        if filters.order_id is not None:
            statement = statement.where(FillModel.order_id == filters.order_id)
        if filters.position_id is not None:
            statement = statement.where(FillModel.position_id == filters.position_id)
        if filters.executed_from is not None:
            statement = statement.where(FillModel.executed_at >= filters.executed_from)
        if filters.executed_to is not None:
            statement = statement.where(FillModel.executed_at < filters.executed_to)
        if after is not None:
            statement = statement.where(
                or_(
                    FillModel.executed_at < after[0],
                    and_(FillModel.executed_at == after[0], FillModel.id < after[1]),
                )
            )
        statement = statement.order_by(FillModel.executed_at.desc(), FillModel.id.desc()).limit(
            limit
        )
        return [self._with_symbol(model) for model in self._session.scalars(statement).all()]

    def aggregate_stats(
        self,
        *,
        executed_from: datetime,
        executed_to: datetime,
        instrument_id: UUID | None = None,
    ) -> TradeStatsAggregate:
        statement = select(
            func.coalesce(func.sum(FillModel.notional), 0),
            func.count(FillModel.id),
            func.coalesce(func.sum(FillModel.fee), 0),
            func.count(func.distinct(FillModel.user_id)),
        ).where(
            FillModel.executed_at >= executed_from,
            FillModel.executed_at < executed_to,
        )
        if instrument_id is not None:
            statement = statement.where(FillModel.instrument_id == instrument_id)
        volume, count, fees, users = self._session.execute(statement).one()
        return TradeStatsAggregate(
            total_volume=Decimal(volume),
            total_fills=int(count),
            total_fees=Decimal(fees),
            active_users=int(users),
        )

    def _with_symbol(self, model: FillModel) -> Fill:
        fill = _to_fill(model)
        instrument = self._session.get(InstrumentModel, model.instrument_id)
        fill.symbol = instrument.symbol if instrument is not None else ""
        return fill
