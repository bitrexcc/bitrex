"""Runtime configuration handed to application services.

The application layer never reads environment variables. Infrastructure builds this frozen object
from typed settings and injects it (``bitrex.infrastructure.configuration.settings``).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from bitrex.domain.market import TriggerBy


@dataclass(frozen=True, slots=True)
class AppConfig:
    app_name: str
    app_version: str
    environment: str
    settlement_asset: str
    initial_virtual_balance: Decimal
    trading_enabled: bool
    slippage_bps: Decimal
    market_data_max_staleness_seconds: int
    default_trigger_by: TriggerBy
    access_token_ttl_seconds: int
    refresh_token_ttl_days: int
    session_absolute_ttl_days: int
    idempotency_ttl_hours: int
    maker_fee_rate: Decimal
    taker_fee_rate: Decimal
    maintenance_margin_rate: Decimal
    admin_bootstrap_role: str = "ADMIN"

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"
