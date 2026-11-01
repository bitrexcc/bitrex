"""Composition root.

This is the **only** presentation module allowed to import ``infrastructure``
(``docs/ARCHITECTURE.md`` §2). It builds concrete adapters and injects them into application services;
routers and schemas never see an adapter directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

from bitrex.application.config import AppConfig
from bitrex.application.ports.market_data import IMarketDataProvider
from bitrex.application.ports.repositories import IUnitOfWork
from bitrex.application.services.account_service import AccountService
from bitrex.application.services.admin_service import AdminService
from bitrex.application.services.auth_service import AuthService
from bitrex.application.services.error_service import ErrorService
from bitrex.application.services.idempotency_service import IdempotencyService
from bitrex.application.services.market_service import MarketService
from bitrex.application.services.plan_service import PlanService
from bitrex.application.services.trading_service import TradingService
from bitrex.infrastructure.authentication.ip_hash import IpHasher
from bitrex.infrastructure.authentication.passwords import Argon2PasswordHasher
from bitrex.infrastructure.authentication.rate_limit import InMemoryRateLimiter
from bitrex.infrastructure.authentication.tokens import JwtTokenService
from bitrex.infrastructure.configuration.settings import Settings as Settings
from bitrex.infrastructure.configuration.settings import get_settings as get_settings
from bitrex.infrastructure.database.session import (
    Engine,
    SessionFactory,
    create_db_engine,
    create_session_factory,
    ping_database,
)
from bitrex.infrastructure.database.uow import SqlAlchemyUnitOfWork
from bitrex.infrastructure.entitlements.service import DatabaseEntitlementService
from bitrex.infrastructure.market_data.factory import build_market_data_provider
from bitrex.infrastructure.time import SystemClock, UuidGenerator

# Re-exported so other presentation modules depend on the composition root, never on
# ``infrastructure`` directly (enforced by tools/check_architecture.py).
UnitOfWork = SqlAlchemyUnitOfWork
__all__ = [
    "Container",
    "Services",
    "SessionFactory",
    "Settings",
    "UnitOfWork",
    "build_container",
    "build_services",
    "database_ping",
    "get_settings",
]


@dataclass(frozen=True, slots=True)
class Container:
    settings: Settings
    config: AppConfig
    clock: SystemClock
    ids: UuidGenerator
    provider: IMarketDataProvider
    hasher: Argon2PasswordHasher
    tokens: JwtTokenService
    limiter: InMemoryRateLimiter
    ip_hasher: IpHasher
    engine: Engine
    session_factory: SessionFactory
    started_at: datetime

    def new_uow(self) -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(self.session_factory, self.clock)


@dataclass(frozen=True, slots=True)
class Services:
    auth: AuthService
    market: MarketService
    account: AccountService
    trading: TradingService
    plans: PlanService
    admin: AdminService
    errors: ErrorService
    idempotency: IdempotencyService
    entitlements: DatabaseEntitlementService


def build_container(settings: Settings) -> Container:
    clock = SystemClock()
    engine = create_db_engine(settings)
    return Container(
        settings=settings,
        config=settings.to_app_config(),
        clock=clock,
        ids=UuidGenerator(),
        provider=build_market_data_provider(settings, clock),
        hasher=Argon2PasswordHasher(),
        tokens=JwtTokenService(settings),
        limiter=InMemoryRateLimiter(),
        ip_hasher=IpHasher(settings.session_ip_hash_secret),
        engine=engine,
        session_factory=create_session_factory(engine),
        started_at=datetime.now(UTC),
    )


def build_services(uow: SqlAlchemyUnitOfWork, container: Container) -> Services:
    # The SQLAlchemy unit of work implements IUnitOfWork structurally. The cast keeps the
    # application layer typed against its own port while composition remains the single wiring point.
    unit_of_work = cast(IUnitOfWork, uow)
    entitlements = DatabaseEntitlementService(unit_of_work)
    return Services(
        auth=AuthService(
            uow=unit_of_work,
            clock=container.clock,
            ids=container.ids,
            hasher=container.hasher,
            tokens=container.tokens,
            limiter=container.limiter,
            ip_hasher=container.ip_hasher,
            config=container.config,
        ),
        market=MarketService(
            uow=unit_of_work,
            clock=container.clock,
            provider=container.provider,
            config=container.config,
        ),
        account=AccountService(
            uow=unit_of_work,
            clock=container.clock,
            provider=container.provider,
            config=container.config,
        ),
        trading=TradingService(
            uow=unit_of_work,
            clock=container.clock,
            ids=container.ids,
            provider=container.provider,
            entitlements=entitlements,
            limiter=container.limiter,
            config=container.config,
        ),
        plans=PlanService(uow=unit_of_work, entitlements=entitlements),
        admin=AdminService(
            uow=unit_of_work,
            clock=container.clock,
            ids=container.ids,
            provider=container.provider,
            config=container.config,
        ),
        errors=ErrorService(uow=unit_of_work, clock=container.clock, ids=container.ids),
        idempotency=IdempotencyService(
            uow=unit_of_work, clock=container.clock, ids=container.ids, config=container.config
        ),
        entitlements=entitlements,
    )


# Re-exported for routes that need a health probe without touching infrastructure directly.
database_ping = ping_database
