"""Repositories for the event store, admin audit trail, error log and idempotency records.

All four tables are write-once: the repository offers ``add`` and reads only, and the initial migration
installs ``BEFORE UPDATE OR DELETE`` triggers as a second line of defence.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from bitrex.application.ports.repositories import (
    AdminActionFilter,
    ErrorFilter,
    EventFilter,
    SortKey,
)
from bitrex.domain.events import DomainEvent
from bitrex.domain.operations import (
    AdminAction,
    AdminOutcome,
    ErrorLogEntry,
    ErrorSeverity,
    IdempotencyRecord,
)
from bitrex.infrastructure.database.models import (
    AdminActionModel,
    ErrorLogModel,
    EventModel,
    IdempotencyKeyModel,
)


class PostgresEventStore:
    """Append-only event store with per-aggregate monotonic versions.

    ``aggregate_version`` is assigned inside the same transaction as the state change as
    ``max(version) + 1`` for the aggregate. The unique constraint on
    ``(aggregate_type, aggregate_id, aggregate_version)`` turns a concurrent collision into a visible
    conflict rather than silently duplicating ordering.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def append(self, event: DomainEvent) -> DomainEvent:
        current = self._session.scalar(
            select(EventModel.aggregate_version)
            .where(
                EventModel.aggregate_type == event.aggregate_type,
                EventModel.aggregate_id == event.aggregate_id,
            )
            .order_by(EventModel.aggregate_version.desc())
            .limit(1)
        )
        version = (current or 0) + 1
        recorded_at = event.recorded_at or datetime.now(UTC)
        model = EventModel(
            event_id=event.event_id,
            event_type=event.event_type,
            schema_version=event.schema_version,
            aggregate_type=event.aggregate_type,
            aggregate_id=event.aggregate_id,
            aggregate_version=version,
            user_id=event.user_id,
            occurred_at=event.occurred_at,
            recorded_at=recorded_at,
            correlation_id=event.correlation_id,
            causation_id=event.causation_id,
            idempotency_key=event.idempotency_key,
            payload=event.payload,
        )
        self._session.add(model)
        self._session.flush()
        return DomainEvent(
            event_id=event.event_id,
            event_type=event.event_type,
            schema_version=event.schema_version,
            aggregate_type=event.aggregate_type,
            aggregate_id=event.aggregate_id,
            aggregate_version=version,
            occurred_at=event.occurred_at,
            correlation_id=event.correlation_id,
            causation_id=event.causation_id,
            user_id=event.user_id,
            payload=event.payload,
            idempotency_key=event.idempotency_key,
            recorded_at=recorded_at,
            sequence=model.sequence,
        )

    def list_events(
        self, filters: EventFilter, *, after_sequence: int | None, limit: int
    ) -> list[DomainEvent]:
        statement = select(EventModel)
        if filters.event_types:
            statement = statement.where(EventModel.event_type.in_(list(filters.event_types)))
        if filters.user_id is not None:
            statement = statement.where(EventModel.user_id == filters.user_id)
        if filters.aggregate_type is not None:
            statement = statement.where(EventModel.aggregate_type == filters.aggregate_type)
        if filters.aggregate_id is not None:
            statement = statement.where(EventModel.aggregate_id == filters.aggregate_id)
        if filters.correlation_id is not None:
            statement = statement.where(EventModel.correlation_id == filters.correlation_id)
        if filters.event_id is not None:
            statement = statement.where(EventModel.event_id == filters.event_id)
        if filters.occurred_from is not None:
            statement = statement.where(EventModel.occurred_at >= filters.occurred_from)
        if filters.occurred_to is not None:
            statement = statement.where(EventModel.occurred_at < filters.occurred_to)
        if after_sequence is not None:
            statement = statement.where(EventModel.sequence < after_sequence)
        statement = statement.order_by(EventModel.sequence.desc()).limit(limit)

        return [
            DomainEvent(
                event_id=model.event_id,
                event_type=model.event_type,
                schema_version=model.schema_version,
                aggregate_type=model.aggregate_type,
                aggregate_id=model.aggregate_id,
                aggregate_version=model.aggregate_version,
                occurred_at=model.occurred_at,
                correlation_id=model.correlation_id,
                causation_id=model.causation_id,
                user_id=model.user_id,
                payload=model.payload,
                idempotency_key=model.idempotency_key,
                recorded_at=model.recorded_at,
                sequence=model.sequence,
            )
            for model in self._session.scalars(statement).all()
        ]


class SqlAlchemyAdminActionRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, action: AdminAction) -> None:
        self._session.add(
            AdminActionModel(
                id=action.id,
                actor_user_id=action.actor_user_id,
                actor_email=action.actor_email,
                action=action.action,
                target_type=action.target_type,
                target_id=action.target_id,
                outcome=action.outcome.value,
                reason=action.reason,
                metadata_=action.metadata,
                correlation_id=action.correlation_id,
                occurred_at=action.occurred_at,
                recorded_at=action.recorded_at,
            )
        )
        self._session.flush()

    def list_actions(
        self, filters: AdminActionFilter, *, after: SortKey | None, limit: int
    ) -> list[AdminAction]:
        statement = select(AdminActionModel)
        if filters.actor_user_id is not None:
            statement = statement.where(AdminActionModel.actor_user_id == filters.actor_user_id)
        if filters.target_type is not None:
            statement = statement.where(AdminActionModel.target_type == filters.target_type)
        if filters.target_id is not None:
            statement = statement.where(AdminActionModel.target_id == filters.target_id)
        if filters.actions:
            statement = statement.where(AdminActionModel.action.in_(list(filters.actions)))
        if filters.outcomes:
            statement = statement.where(
                AdminActionModel.outcome.in_([outcome.value for outcome in filters.outcomes])
            )
        if filters.correlation_id is not None:
            statement = statement.where(AdminActionModel.correlation_id == filters.correlation_id)
        if filters.occurred_from is not None:
            statement = statement.where(AdminActionModel.occurred_at >= filters.occurred_from)
        if filters.occurred_to is not None:
            statement = statement.where(AdminActionModel.occurred_at < filters.occurred_to)
        if after is not None:
            statement = statement.where(
                or_(
                    AdminActionModel.occurred_at < after[0],
                    and_(
                        AdminActionModel.occurred_at == after[0],
                        AdminActionModel.id < after[1],
                    ),
                )
            )
        statement = statement.order_by(
            AdminActionModel.occurred_at.desc(), AdminActionModel.id.desc()
        ).limit(limit)

        return [
            AdminAction(
                id=model.id,
                actor_user_id=model.actor_user_id,
                actor_email=model.actor_email,
                action=model.action,
                target_type=model.target_type,
                target_id=model.target_id,
                outcome=AdminOutcome(model.outcome),
                reason=model.reason,
                metadata=model.metadata_,
                correlation_id=model.correlation_id,
                occurred_at=model.occurred_at,
                recorded_at=model.recorded_at,
            )
            for model in self._session.scalars(statement).all()
        ]


class SqlAlchemyErrorLogRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, entry: ErrorLogEntry) -> None:
        self._session.add(
            ErrorLogModel(
                id=entry.id,
                severity=entry.severity.value,
                message=entry.message,
                error_code=entry.error_code,
                request_id=entry.request_id,
                correlation_id=entry.correlation_id,
                user_id=entry.user_id,
                metadata_=entry.metadata,
                occurred_at=entry.occurred_at,
                source=entry.source,
            )
        )
        self._session.flush()

    def list_errors(
        self, filters: ErrorFilter, *, after: SortKey | None, limit: int
    ) -> list[ErrorLogEntry]:
        statement = select(ErrorLogModel)
        if filters.severities:
            statement = statement.where(
                ErrorLogModel.severity.in_([severity.value for severity in filters.severities])
            )
        if filters.occurred_from is not None:
            statement = statement.where(ErrorLogModel.occurred_at >= filters.occurred_from)
        if filters.occurred_to is not None:
            statement = statement.where(ErrorLogModel.occurred_at < filters.occurred_to)
        if filters.request_id is not None:
            statement = statement.where(ErrorLogModel.request_id == filters.request_id)
        if filters.correlation_id is not None:
            statement = statement.where(ErrorLogModel.correlation_id == filters.correlation_id)
        if after is not None:
            statement = statement.where(
                or_(
                    ErrorLogModel.occurred_at < after[0],
                    and_(ErrorLogModel.occurred_at == after[0], ErrorLogModel.id < after[1]),
                )
            )
        statement = statement.order_by(
            ErrorLogModel.occurred_at.desc(), ErrorLogModel.id.desc()
        ).limit(limit)

        return [
            ErrorLogEntry(
                id=model.id,
                severity=ErrorSeverity(model.severity),
                message=model.message,
                error_code=model.error_code,
                request_id=model.request_id,
                correlation_id=model.correlation_id,
                user_id=model.user_id,
                metadata=model.metadata_,
                occurred_at=model.occurred_at,
                source=model.source,
            )
            for model in self._session.scalars(statement).all()
        ]


class SqlAlchemyIdempotencyRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def get(self, *, user_id: UUID, route: str, key: str) -> IdempotencyRecord | None:
        model = self._session.scalar(
            select(IdempotencyKeyModel).where(
                IdempotencyKeyModel.user_id == user_id,
                IdempotencyKeyModel.route == route,
                IdempotencyKeyModel.key == key,
            )
        )
        if model is None:
            return None
        return IdempotencyRecord(
            id=model.id,
            user_id=model.user_id,
            route=model.route,
            key=model.key,
            request_hash=model.request_hash,
            status_code=model.status_code,
            response_body=model.response_body,
            created_at=model.created_at,
            expires_at=model.expires_at,
        )

    def add(self, record: IdempotencyRecord) -> None:
        self._session.add(
            IdempotencyKeyModel(
                id=record.id,
                user_id=record.user_id,
                route=record.route,
                key=record.key,
                request_hash=record.request_hash,
                status_code=record.status_code,
                response_body=record.response_body,
                created_at=record.created_at,
                expires_at=record.expires_at,
            )
        )
        self._session.flush()

    def purge_expired(self, now: datetime) -> int:
        expired = self._session.scalars(
            select(IdempotencyKeyModel).where(IdempotencyKeyModel.expires_at <= now)
        ).all()
        for model in expired:
            self._session.delete(model)
        self._session.flush()
        return len(expired)


def ensure_sequence(values: Sequence[int]) -> list[int]:
    return sorted(values)
