"""SQLAlchemy engine and session factory.

The backend uses synchronous SQLAlchemy 2 with psycopg 3. Transactions are owned by the application
layer through the unit of work; this module only builds engines and sessions.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine as Engine
from sqlalchemy.orm import Session, sessionmaker

from bitrex.infrastructure.configuration.settings import Settings

#: Type alias re-exported so the composition root never imports SQLAlchemy itself.
SessionFactory = sessionmaker[Session]


def create_db_engine(settings: Settings) -> Engine:
    return create_engine(
        settings.database_url,
        pool_size=settings.database_pool_size,
        pool_timeout=settings.database_pool_timeout_seconds,
        pool_pre_ping=True,
        echo=settings.database_echo,
        future=True,
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False, future=True)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    finally:
        session.close()


def ping_database(session_factory: SessionFactory) -> tuple[bool, int]:
    """Measure database reachability and latency for the admin system-status endpoint."""

    started = datetime.now(UTC)
    try:
        with session_factory() as session:
            session.execute(text("SELECT 1"))
        latency = int((datetime.now(UTC) - started).total_seconds() * 1000)
        return True, latency
    except Exception:
        return False, 0
