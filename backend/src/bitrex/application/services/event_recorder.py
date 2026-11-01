"""Domain event construction and transactional persistence.

Events are appended through ``IUnitOfWork.events`` inside the caller's transaction: no dual write, no
"emit after commit" best effort (``docs/ARCHITECTURE.md`` §5).
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from bitrex.application.ports.clock import IClock, IIdGenerator
from bitrex.application.ports.repositories import IUnitOfWork
from bitrex.domain.events import AggregateType, DomainEvent


class EventRecorder:
    def __init__(self, uow: IUnitOfWork, clock: IClock, ids: IIdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def record(
        self,
        *,
        event_type: str,
        aggregate_type: AggregateType | str,
        aggregate_id: UUID,
        user_id: UUID | None,
        payload: dict[str, Any],
        correlation_id: UUID | None = None,
        causation_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> DomainEvent:
        event = DomainEvent(
            event_id=self._ids.new_id(),
            event_type=event_type,
            schema_version=1,
            aggregate_type=str(aggregate_type),
            aggregate_id=aggregate_id,
            # Assigned by the event store as ``max(aggregate_version) + 1`` inside the same
            # transaction, so repeated transitions of one aggregate never collide.
            aggregate_version=0,
            occurred_at=self._clock.now(),
            correlation_id=correlation_id,
            causation_id=causation_id,
            user_id=user_id,
            payload=payload,
            idempotency_key=idempotency_key,
        )
        return self._uow.events.append(event)
