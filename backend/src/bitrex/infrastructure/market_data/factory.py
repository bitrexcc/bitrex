"""Configuration-driven provider selection (``docs/ARCHITECTURE.md`` §8).

The composition root calls this; use cases only ever see ``IMarketDataProvider``.
"""

from __future__ import annotations

from bitrex.application.ports.clock import IClock
from bitrex.application.ports.market_data import IMarketDataProvider
from bitrex.infrastructure.configuration.settings import Settings
from bitrex.infrastructure.market_data.binance import BinanceMarketDataProvider
from bitrex.infrastructure.market_data.simulated import SimulatedMarketDataProvider
from bitrex.infrastructure.market_data.unavailable import UnavailableMarketDataProvider


def build_market_data_provider(settings: Settings, clock: IClock) -> IMarketDataProvider:
    provider = settings.market_data_provider

    if provider == "binance":
        return BinanceMarketDataProvider(
            base_url=settings.binance_api_base_url,
            timeout_seconds=settings.market_data_timeout_seconds,
            max_staleness_seconds=settings.market_data_max_staleness_seconds,
            clock=clock,
        )
    if provider == "simulation":
        return SimulatedMarketDataProvider(prices=settings.simulation_price_map(), clock=clock)
    return UnavailableMarketDataProvider()
