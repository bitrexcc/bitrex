"""Administration use cases.

Authorization is enforced here *and* in a shared presentation dependency: an admin check that exists
only in a route decorator is one refactor away from being lost. Every mutating operation writes an
``admin_actions`` row (success, failure, or denial) and emits a domain event where a business state
actually changed.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from bitrex.application import limits, validation
from bitrex.application.config import AppConfig
from bitrex.application.dto import (
    AdminFillRow,
    AdminOrderRow,
    AdminPositionRow,
    AdminUserDetail,
    AdminUserSummary,
    MarketDataHealth,
    PricedPosition,
    SystemStatusView,
    TradeStats,
)
from bitrex.application.pagination import (
    Page,
    build_page,
    decode_sequence_cursor,
    decode_time_cursor,
    encode_sequence_cursor,
    encode_time_cursor,
    validate_limit,
)
from bitrex.application.ports.clock import IClock, IIdGenerator
from bitrex.application.ports.market_data import IMarketDataProvider
from bitrex.application.ports.repositories import (
    AdminActionFilter,
    ErrorFilter,
    EventFilter,
    FillFilter,
    IUnitOfWork,
    OrderFilter,
    PositionFilter,
    UserFilter,
)
from bitrex.application.services.account_service import AccountService
from bitrex.application.services.event_recorder import EventRecorder
from bitrex.application.services.valuations import build_balance_snapshot, quote_map
from bitrex.domain.errors import AdminRequired, Forbidden, NotFound
from bitrex.domain.events import AggregateType, DomainEvent, EventType
from bitrex.domain.identity import User, UserStatus
from bitrex.domain.instruments import Instrument
from bitrex.domain.market import Quote
from bitrex.domain.operations import (
    AdminAction,
    AdminOutcome,
    ErrorLogEntry,
    ErrorSeverity,
    FeatureFlag,
)
from bitrex.domain.orders import OrderStatus, OrderType
from bitrex.domain.positions import Position, PositionStatus


class AdminService:
    def __init__(
        self,
        *,
        uow: IUnitOfWork,
        clock: IClock,
        ids: IIdGenerator,
        provider: IMarketDataProvider,
        config: AppConfig,
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids
        self._provider = provider
        self._config = config
        self._accounts = AccountService(uow=uow, clock=clock, provider=provider, config=config)
        self._events = EventRecorder(uow, clock, ids)

    # --- users -----------------------------------------------------------------------------

    def list_users(
        self,
        *,
        actor: User,
        q: str | None,
        statuses: Sequence[UserStatus],
        has_open_positions: bool | None,
        registered_from: datetime | None,
        registered_to: datetime | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[AdminUserSummary]:
        self._require_admin(actor)
        resolved_limit = validate_limit(limit)
        search = validation.validate_search_text(q)
        fingerprint = (
            f"admin-users:{search}:{'|'.join(sorted(status.value for status in statuses))}:"
            f"{has_open_positions}:{registered_from}:{registered_to}"
        )
        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None

        users = self._uow.users.list_users(
            UserFilter(
                q=search,
                statuses=tuple(statuses),
                has_open_positions=has_open_positions,
                registered_from=registered_from,
                registered_to=registered_to,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        page = build_page(
            users,
            limit=resolved_limit,
            cursor_of=lambda item: encode_time_cursor(
                item.created_at, item.id, fingerprint=fingerprint
            ),
        )
        return Page(
            items=self._summaries(page.items),
            limit=page.limit,
            has_more=page.has_more,
            next_cursor=page.next_cursor,
        )

    def get_user(
        self, *, actor: User, user_id: UUID, correlation_id: UUID | None
    ) -> AdminUserDetail:
        self._require_admin(actor)
        target = self._uow.users.get(user_id)
        if target is None:
            raise NotFound("Unknown user.")

        # Sensitive read: audited (documented PROPOSED policy — API.md §14).
        self._audit(
            actor=actor,
            action="user.read",
            target_type="USER",
            target_id=user_id,
            outcome=AdminOutcome.SUCCESS,
            reason=None,
            correlation_id=correlation_id,
            metadata={},
        )

        summary = self._summaries([target])[0]
        positions = self._uow.positions.list_open_for_user(user_id)
        recent_orders = self._uow.orders.list_orders(
            OrderFilter(user_id=user_id), after=None, limit=20
        )
        return AdminUserDetail(
            summary=summary,
            positions=self._priced(positions),
            recent_orders=recent_orders,
        )

    def block_user(
        self,
        *,
        actor: User,
        user_id: UUID,
        reason: str,
        correlation_id: UUID | None,
    ) -> AdminUserSummary:
        self._require_admin(actor)
        target = self._uow.users.get(user_id)
        if target is None:
            raise NotFound("Unknown user.")

        if target.id == actor.id:
            self._deny(actor, "user.block", user_id, reason, correlation_id, "self block")
            raise Forbidden("You cannot block your own account.")
        if target.is_admin:
            self._deny(actor, "user.block", user_id, reason, correlation_id, "target is an admin")
            raise Forbidden("You cannot block another administrator.")

        if target.status is UserStatus.BLOCKED:
            return self._summaries([target])[0]

        now = self._clock.now()
        target.block(reason, now)
        self._uow.users.save(target)
        # Blocking revokes sessions immediately; ledger, positions and subscription are untouched.
        self._uow.sessions.revoke_all_for_user(target.id, now)

        self._audit(
            actor=actor,
            action="user.block",
            target_type="USER",
            target_id=target.id,
            outcome=AdminOutcome.SUCCESS,
            reason=reason,
            correlation_id=correlation_id,
            metadata={"status": target.status.value},
        )
        self._events.record(
            event_type=EventType.USER_BLOCKED,
            aggregate_type=AggregateType.USER,
            aggregate_id=target.id,
            user_id=target.id,
            payload={"reason": reason, "actorUserId": str(actor.id)},
            correlation_id=correlation_id,
        )
        return self._summaries([target])[0]

    def unblock_user(
        self,
        *,
        actor: User,
        user_id: UUID,
        reason: str,
        correlation_id: UUID | None,
    ) -> AdminUserSummary:
        self._require_admin(actor)
        target = self._uow.users.get(user_id)
        if target is None:
            raise NotFound("Unknown user.")

        if target.status is not UserStatus.BLOCKED:
            return self._summaries([target])[0]

        target.unblock(self._clock.now())
        self._uow.users.save(target)

        self._audit(
            actor=actor,
            action="user.unblock",
            target_type="USER",
            target_id=target.id,
            outcome=AdminOutcome.SUCCESS,
            reason=reason,
            correlation_id=correlation_id,
            metadata={"status": target.status.value},
        )
        self._events.record(
            event_type=EventType.USER_UNBLOCKED,
            aggregate_type=AggregateType.USER,
            aggregate_id=target.id,
            user_id=target.id,
            payload={"reason": reason, "actorUserId": str(actor.id)},
            correlation_id=correlation_id,
        )
        return self._summaries([target])[0]

    # --- events ----------------------------------------------------------------------------

    def list_events(
        self,
        *,
        actor: User,
        event_types: Sequence[str],
        user_id: UUID | None,
        aggregate_type: str | None,
        aggregate_id: UUID | None,
        correlation_id: UUID | None,
        event_id: UUID | None,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[DomainEvent]:
        self._require_admin(actor)
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"admin-events:{'|'.join(sorted(event_types))}:{user_id}:{aggregate_type}:"
            f"{aggregate_id}:{correlation_id}:{event_id}:{occurred_from}:{occurred_to}"
        )
        after_sequence = decode_sequence_cursor(cursor, fingerprint=fingerprint) if cursor else None
        rows = self._uow.events.list_events(
            EventFilter(
                event_types=tuple(event_types),
                user_id=user_id,
                aggregate_type=aggregate_type,
                aggregate_id=aggregate_id,
                correlation_id=correlation_id,
                event_id=event_id,
                occurred_from=occurred_from,
                occurred_to=occurred_to,
            ),
            after_sequence=after_sequence,
            limit=resolved_limit + 1,
        )
        return build_page(
            rows,
            limit=resolved_limit,
            cursor_of=lambda item: encode_sequence_cursor(item.sequence, fingerprint=fingerprint),
        )

    # --- cross-user views ------------------------------------------------------------------

    def list_orders(
        self,
        *,
        actor: User,
        user_id: UUID | None,
        instrument_id: UUID | None,
        statuses: Sequence[OrderStatus],
        order_type: OrderType | None,
        created_from: datetime | None,
        created_to: datetime | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[AdminOrderRow]:
        self._require_admin(actor)
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"admin-orders:{user_id}:{instrument_id}:"
            f"{'|'.join(sorted(status.value for status in statuses))}:"
            f"{order_type.value if order_type else ''}:{created_from}:{created_to}"
        )
        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None
        orders = self._uow.orders.list_orders(
            OrderFilter(
                user_id=user_id,
                statuses=tuple(statuses),
                instrument_id=instrument_id,
                types=(order_type,) if order_type else (),
                created_from=created_from,
                created_to=created_to,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        page = build_page(
            orders,
            limit=resolved_limit,
            cursor_of=lambda item: encode_time_cursor(
                item.created_at, item.id, fingerprint=fingerprint
            ),
        )
        emails = {
            identifier: user.email
            for identifier, user in self._uow.users.get_many(
                [order.user_id for order in page.items]
            ).items()
        }
        return Page(
            items=[
                AdminOrderRow(order=order, user_email=emails.get(order.user_id, ""))
                for order in page.items
            ],
            limit=page.limit,
            has_more=page.has_more,
            next_cursor=page.next_cursor,
        )

    def list_positions(
        self,
        *,
        actor: User,
        statuses: Sequence[PositionStatus],
        user_id: UUID | None,
        instrument_id: UUID | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[AdminPositionRow]:
        self._require_admin(actor)
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"admin-positions:{'|'.join(sorted(status.value for status in statuses))}:"
            f"{user_id}:{instrument_id}"
        )
        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None
        positions = self._uow.positions.list_positions(
            PositionFilter(
                user_id=user_id,
                statuses=tuple(statuses),
                instrument_id=instrument_id,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        page = build_page(
            positions,
            limit=resolved_limit,
            cursor_of=lambda item: encode_time_cursor(
                item.updated_at, item.id, fingerprint=fingerprint
            ),
        )
        users = self._uow.users.get_many([position.user_id for position in page.items])
        priced = self._priced(page.items)
        return Page(
            items=[
                AdminPositionRow(
                    priced=item,
                    user_status=(
                        users[item.position.user_id].status.value
                        if item.position.user_id in users
                        else UserStatus.ACTIVE.value
                    ),
                )
                for item in priced
            ],
            limit=page.limit,
            has_more=page.has_more,
            next_cursor=page.next_cursor,
        )

    def list_trades(
        self,
        *,
        actor: User,
        user_id: UUID | None,
        instrument_id: UUID | None,
        order_id: UUID | None,
        executed_from: datetime | None,
        executed_to: datetime | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[AdminFillRow]:
        self._require_admin(actor)
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"admin-trades:{user_id}:{instrument_id}:{order_id}:{executed_from}:{executed_to}"
        )
        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None
        fills = self._uow.fills.list_fills(
            FillFilter(
                user_id=user_id,
                instrument_id=instrument_id,
                order_id=order_id,
                executed_from=executed_from,
                executed_to=executed_to,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        page = build_page(
            fills,
            limit=resolved_limit,
            cursor_of=lambda item: encode_time_cursor(
                item.executed_at, item.id, fingerprint=fingerprint
            ),
        )
        emails = {
            identifier: user.email
            for identifier, user in self._uow.users.get_many(
                [fill.user_id for fill in page.items]
            ).items()
        }
        return Page(
            items=[
                AdminFillRow(fill=fill, user_email=emails.get(fill.user_id, ""))
                for fill in page.items
            ],
            limit=page.limit,
            has_more=page.has_more,
            next_cursor=page.next_cursor,
        )

    def trade_stats(
        self,
        *,
        actor: User,
        window_from: datetime,
        window_to: datetime,
        instrument_id: UUID | None,
    ) -> TradeStats:
        self._require_admin(actor)
        aggregate = self._uow.fills.aggregate_stats(
            executed_from=window_from,
            executed_to=window_to,
            instrument_id=instrument_id,
        )
        return TradeStats(
            window_from=window_from,
            window_to=window_to,
            total_volume=aggregate.total_volume,
            total_fills=aggregate.total_fills,
            total_fees=aggregate.total_fees,
            active_users=aggregate.active_users,
            open_positions=self._uow.positions.count_open(),
            open_orders=self._uow.orders.count_working(),
        )

    # --- system ----------------------------------------------------------------------------

    def system_status(
        self,
        *,
        actor: User,
        database_status: str,
        database_latency_ms: int,
        uptime_seconds: int,
    ) -> SystemStatusView:
        self._require_admin(actor)
        now = self._clock.now()
        last_update = self._provider.last_update_at()
        staleness = int((now - last_update).total_seconds()) if last_update is not None else 0
        return SystemStatusView(
            database_status=database_status,
            database_latency_ms=database_latency_ms,
            market_data=MarketDataHealth(
                status=self._provider.status().value,
                provider=self._provider.name,
                last_update_at=last_update,
                staleness_seconds=staleness,
            ),
            trading_enabled=self._config.trading_enabled,
            app_version=self._config.app_version,
            server_time=now,
            uptime_seconds=uptime_seconds,
        )

    def list_errors(
        self,
        *,
        actor: User,
        severities: Sequence[ErrorSeverity],
        occurred_from: datetime | None,
        occurred_to: datetime | None,
        request_id: str | None,
        correlation_id: str | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[ErrorLogEntry]:
        self._require_admin(actor)
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"admin-errors:{'|'.join(sorted(severity.value for severity in severities))}:"
            f"{occurred_from}:{occurred_to}:{request_id}:{correlation_id}"
        )
        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None
        rows = self._uow.error_logs.list_errors(
            ErrorFilter(
                severities=tuple(severities),
                occurred_from=occurred_from,
                occurred_to=occurred_to,
                request_id=request_id,
                correlation_id=correlation_id,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        return build_page(
            rows,
            limit=resolved_limit,
            cursor_of=lambda item: encode_time_cursor(
                item.occurred_at, item.id, fingerprint=fingerprint
            ),
        )

    def list_flags(self, *, actor: User) -> list[FeatureFlag]:
        self._require_admin(actor)
        return self._uow.flags.list_flags()

    def update_flag(
        self,
        *,
        actor: User,
        key: str,
        enabled: bool,
        reason: str,
        correlation_id: UUID | None,
    ) -> FeatureFlag:
        self._require_admin(actor)
        existing = self._uow.flags.get(key)
        if existing is None:
            raise NotFound("Unknown feature flag.")

        updated = self._uow.flags.update(
            key, enabled=enabled, updated_by=actor.id, now=self._clock.now()
        )
        if updated is None:  # pragma: no cover - guarded by the existence check above
            raise NotFound("Unknown feature flag.")

        self._audit(
            actor=actor,
            action="feature_flag.update",
            target_type="FEATURE_FLAG",
            target_id=None,
            outcome=AdminOutcome.SUCCESS,
            reason=reason,
            correlation_id=correlation_id,
            metadata={"key": key, "oldValue": existing.enabled, "newValue": enabled},
        )
        self._events.record(
            event_type=EventType.FEATURE_FLAG_CHANGED,
            aggregate_type=AggregateType.FEATURE_FLAG,
            aggregate_id=actor.id,
            user_id=actor.id,
            payload={"key": key, "enabled": enabled, "previous": existing.enabled},
            correlation_id=correlation_id,
        )
        return updated

    def list_actions(
        self,
        *,
        actor: User,
        actor_user_id: UUID | None,
        target_type: str | None,
        target_id: UUID | None,
        actions: Sequence[str],
        outcomes: Sequence[AdminOutcome],
        correlation_id: UUID | None,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
        cursor: str | None,
        limit: int | None,
    ) -> Page[AdminAction]:
        self._require_admin(actor)
        resolved_limit = validate_limit(limit)
        fingerprint = (
            f"admin-actions:{actor_user_id}:{target_type}:{target_id}:"
            f"{'|'.join(sorted(actions))}:{'|'.join(sorted(outcome.value for outcome in outcomes))}:"
            f"{correlation_id}:{occurred_from}:{occurred_to}"
        )
        after = decode_time_cursor(cursor, fingerprint=fingerprint) if cursor else None
        rows = self._uow.admin_actions.list_actions(
            AdminActionFilter(
                actor_user_id=actor_user_id,
                target_type=target_type,
                target_id=target_id,
                actions=tuple(actions),
                outcomes=tuple(outcomes),
                correlation_id=correlation_id,
                occurred_from=occurred_from,
                occurred_to=occurred_to,
            ),
            after=after,
            limit=resolved_limit + 1,
        )
        return build_page(
            rows,
            limit=resolved_limit,
            cursor_of=lambda item: encode_time_cursor(
                item.occurred_at, item.id, fingerprint=fingerprint
            ),
        )

    def default_stats_window(self) -> tuple[datetime, datetime]:
        now = self._clock.now()
        return now - timedelta(hours=limits.STATS_DEFAULT_WINDOW_HOURS), now

    # --- internals -------------------------------------------------------------------------

    def _require_admin(self, actor: User) -> None:
        if not actor.is_admin:
            raise AdminRequired()

    def _summaries(self, users: Sequence[User]) -> list[AdminUserSummary]:
        summaries: list[AdminUserSummary] = []
        for user in users:
            positions = self._uow.positions.list_open_for_user(user.id)
            quotes = self._quotes_for(positions)
            balance = build_balance_snapshot(
                uow=self._uow,
                user_id=user.id,
                config=self._config,
                positions=positions,
                quotes=quotes,
                as_of=self._clock.now(),
            )
            summaries.append(
                AdminUserSummary(
                    user=user,
                    balance=balance,
                    open_position_count=len(positions),
                    open_order_count=self._uow.orders.count_working(user_id=user.id),
                )
            )
        return summaries

    def _priced(self, positions: list[Position]) -> list[PricedPosition]:
        return self._accounts.priced_positions(positions)

    def _quotes_for(self, positions: Sequence[Position]) -> dict[str, Quote]:
        if not positions:
            return {}
        instruments: list[Instrument] = []
        seen: set[UUID] = set()
        for position in positions:
            if position.instrument_id in seen:
                continue
            seen.add(position.instrument_id)
            instrument = self._uow.instruments.get(position.instrument_id)
            if instrument is not None:
                instruments.append(instrument)
        if not instruments:
            return {}
        return quote_map(self._provider.snapshot(instruments).quotes)

    def _deny(
        self,
        actor: User,
        action: str,
        target_id: UUID,
        reason: str,
        correlation_id: UUID | None,
        why: str,
    ) -> None:
        self._audit(
            actor=actor,
            action=action,
            target_type="USER",
            target_id=target_id,
            outcome=AdminOutcome.DENIED,
            reason=reason,
            correlation_id=correlation_id,
            metadata={"reason": why},
        )

    def _audit(
        self,
        *,
        actor: User,
        action: str,
        target_type: str,
        target_id: UUID | None,
        outcome: AdminOutcome,
        reason: str | None,
        correlation_id: UUID | None,
        metadata: dict[str, Any],
    ) -> None:
        now = self._clock.now()
        self._uow.admin_actions.add(
            AdminAction(
                id=self._ids.new_id(),
                actor_user_id=actor.id,
                actor_email=actor.email,
                action=action,
                target_type=target_type,
                target_id=target_id,
                outcome=outcome,
                reason=reason,
                metadata=metadata,
                correlation_id=correlation_id,
                occurred_at=now,
                recorded_at=now,
            )
        )
