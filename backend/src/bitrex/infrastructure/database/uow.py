"""SQLAlchemy unit of work.

One session per unit of work; repositories share it, so a use case's state changes, ledger postings and
events commit atomically. Repositories never commit — only :meth:`SqlAlchemyUnitOfWork.commit` does,
and the application layer decides when.
"""

from __future__ import annotations

from collections.abc import Callable
from types import TracebackType
from typing import Self

from sqlalchemy.orm import Session, sessionmaker

from bitrex.application.ports.clock import IClock
from bitrex.infrastructure.repositories.entitlements import (
    SqlAlchemyFeatureFlagRepository,
    SqlAlchemyPlanRepository,
)
from bitrex.infrastructure.repositories.identity import (
    SqlAlchemyAccountRepository,
    SqlAlchemySessionRepository,
    SqlAlchemyUserRepository,
)
from bitrex.infrastructure.repositories.ledger import SqlAlchemyLedgerRepository
from bitrex.infrastructure.repositories.operations import (
    PostgresEventStore,
    SqlAlchemyAdminActionRepository,
    SqlAlchemyErrorLogRepository,
    SqlAlchemyIdempotencyRepository,
)
from bitrex.infrastructure.repositories.trading import (
    SqlAlchemyFillRepository,
    SqlAlchemyInstrumentRepository,
    SqlAlchemyOrderRepository,
    SqlAlchemyPositionRepository,
)


class SqlAlchemyUnitOfWork:
    users: SqlAlchemyUserRepository
    sessions: SqlAlchemySessionRepository
    accounts: SqlAlchemyAccountRepository
    ledger: SqlAlchemyLedgerRepository
    instruments: SqlAlchemyInstrumentRepository
    orders: SqlAlchemyOrderRepository
    positions: SqlAlchemyPositionRepository
    fills: SqlAlchemyFillRepository
    events: PostgresEventStore
    plans: SqlAlchemyPlanRepository
    flags: SqlAlchemyFeatureFlagRepository
    admin_actions: SqlAlchemyAdminActionRepository
    error_logs: SqlAlchemyErrorLogRepository
    idempotency: SqlAlchemyIdempotencyRepository

    def __init__(self, session_factory: sessionmaker[Session], clock: IClock) -> None:
        self._session_factory = session_factory
        self._clock = clock
        self._session: Session | None = None

    @property
    def session(self) -> Session:
        if self._session is None:
            raise RuntimeError("The unit of work must be entered before it is used.")
        return self._session

    def __enter__(self) -> Self:
        self._session = self._session_factory()
        now = self._clock.now()
        self.users = SqlAlchemyUserRepository(self._session)
        self.sessions = SqlAlchemySessionRepository(self._session)
        self.accounts = SqlAlchemyAccountRepository(self._session)
        self.ledger = SqlAlchemyLedgerRepository(self._session, clock_now=now)
        self.instruments = SqlAlchemyInstrumentRepository(self._session)
        self.orders = SqlAlchemyOrderRepository(self._session)
        self.positions = SqlAlchemyPositionRepository(self._session)
        self.fills = SqlAlchemyFillRepository(self._session)
        self.events = PostgresEventStore(self._session)
        self.plans = SqlAlchemyPlanRepository(self._session)
        self.flags = SqlAlchemyFeatureFlagRepository(self._session)
        self.admin_actions = SqlAlchemyAdminActionRepository(self._session)
        self.error_logs = SqlAlchemyErrorLogRepository(self._session)
        self.idempotency = SqlAlchemyIdempotencyRepository(self._session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._session is None:
            return
        try:
            if exc_type is not None:
                self._session.rollback()
        finally:
            self._session.close()
            self._session = None

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()


UnitOfWorkFactory = Callable[[], SqlAlchemyUnitOfWork]
