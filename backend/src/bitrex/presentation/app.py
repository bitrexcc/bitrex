"""FastAPI application factory.

Wiring only: middleware, error handlers, routers, and (optionally) the simulation loop.

The background loop advances triggers, resting limit orders and liquidation checks at a configured
interval, using its own unit of work per tick so it can never share a request's transaction. Setting
``BITREX_TRADING_LOOP_INTERVAL_SECONDS=0`` disables it; tests drive ``process_market_tick`` directly for
determinism.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from bitrex.presentation.composition import (
    Container,
    Settings,
    build_container,
    build_services,
    get_settings,
)
from bitrex.presentation.errors import install_error_handlers
from bitrex.presentation.middleware import install_middleware

logger = logging.getLogger("bitrex.app")


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()
    logging.basicConfig(
        level=getattr(logging, resolved.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    container = build_container(resolved)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        task: asyncio.Task[None] | None = None
        if resolved.trading_loop_interval_seconds > 0:
            task = asyncio.create_task(_trading_loop(container))
            logger.info(
                "simulation loop enabled (every %ss, provider=%s)",
                resolved.trading_loop_interval_seconds,
                resolved.market_data_provider,
            )
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            container.engine.dispose()

    app = FastAPI(
        title=resolved.app_name,
        version=resolved.app_version,
        description=(
            "Bitrex paper-trading API. Virtual funds only: no real orders, deposits, withdrawals "
            "or payment processing exist."
        ),
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.container = container

    install_middleware(app)
    install_error_handlers(app, uow_factory=container.new_uow)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved.cors_origin_list),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-Id"],
        expose_headers=["X-Request-Id", "Idempotent-Replay", "Retry-After"],
    )

    _install_routers(app)
    return app


def _install_routers(app: FastAPI) -> None:
    from bitrex.presentation.api.routes import (
        account,
        admin,
        auth,
        market,
        plans,
        trading,
    )

    for router in (
        auth.router,
        market.router,
        account.router,
        trading.router,
        plans.router,
        admin.router,
    ):
        app.include_router(router, prefix="/api")


async def _trading_loop(container: Container) -> None:  # pragma: no cover - background worker
    interval = container.settings.trading_loop_interval_seconds
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(_run_tick, container)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("simulation tick failed")


def _run_tick(container: Container) -> None:  # pragma: no cover - exercised through services
    with container.new_uow() as uow:
        services = build_services(uow, container)
        services.trading.process_market_tick()
        uow.commit()


app = create_app()
