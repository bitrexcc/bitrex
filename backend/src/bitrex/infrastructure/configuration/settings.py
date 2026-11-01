"""Typed application settings.

Configuration is read exactly once, through Pydantic settings, from ``BITREX_*`` environment variables
(``backend/.env.example`` documents every name). No module reads ``os.environ`` directly, and the
domain layer never sees configuration objects.

Production fails fast on unsafe values: a placeholder JWT secret, insecure refresh cookies, a
wildcard CORS origin, or a non-PostgreSQL database URL.
"""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from bitrex.application.config import AppConfig
from bitrex.domain.market import TriggerBy

_PLACEHOLDER_MARKERS = ("CHANGE_ME", "change-me", "insecure")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="BITREX_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- runtime ---------------------------------------------------------------------------
    env: str = "development"
    app_name: str = "Bitrex"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    # --- database --------------------------------------------------------------------------
    database_url: str = "postgresql+psycopg://bitrex:bitrex_local_dev@localhost:5432/bitrex"
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_pool_timeout_seconds: int = Field(default=10, ge=1)
    database_echo: bool = False

    # --- authentication --------------------------------------------------------------------
    jwt_secret: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "bitrex"
    jwt_audience: str = "bitrex-api"
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    refresh_token_ttl_days: int = Field(default=30, ge=1, le=365)
    session_absolute_ttl_days: int = Field(default=30, ge=1, le=365)
    session_ip_hash_secret: str = "dev-only-insecure-ip-hash-secret"
    refresh_cookie_name: str = "bitrex_refresh"
    refresh_cookie_path: str = "/api/auth"
    refresh_cookie_secure: bool = False

    # --- virtual funds ---------------------------------------------------------------------
    bootstrap_initial_balance: Decimal = Field(default=Decimal("10000.00000000"), gt=0)
    bootstrap_settlement_asset: str = "USDT"

    # --- http ------------------------------------------------------------------------------
    cors_origins: str = "http://localhost:3000"
    admin_rate_limit_per_minute: int = Field(default=20, ge=1)

    # --- market data -----------------------------------------------------------------------
    market_data_provider: str = "none"
    market_data_max_staleness_seconds: int = Field(default=10, ge=1)
    binance_api_base_url: str = "https://api.binance.com"
    market_data_timeout_seconds: int = Field(default=5, ge=1, le=60)
    simulation_prices: str = "BTCUSDT=65000.00,ETHUSDT=3200.00,SOLUSDT=150.00"
    simulation_mark_price_offset_bps: Decimal = Decimal("0")

    # --- trading (documented proposed defaults) --------------------------------------------
    trading_enabled: bool = True
    trading_loop_interval_seconds: int = Field(default=5, ge=0, le=300)
    slippage_bps: Decimal = Field(default=Decimal("5"), ge=0, le=1000)
    maker_fee_bps: Decimal = Field(default=Decimal("2"), ge=0, le=1000)
    taker_fee_bps: Decimal = Field(default=Decimal("5"), ge=0, le=1000)
    maintenance_margin_rate: Decimal = Field(default=Decimal("0.005"), ge=0, le=1)
    default_max_leverage: int = Field(default=20, ge=1, le=125)
    default_trigger_by: TriggerBy = TriggerBy.MARK_PRICE
    idempotency_ttl_hours: int = Field(default=24, ge=1)

    @field_validator("market_data_provider")
    @classmethod
    def _validate_provider(cls, value: str) -> str:
        normalized = value.strip().lower()
        allowed = {"none", "simulation", "binance"}
        if normalized not in allowed:
            raise ValueError(f"market_data_provider must be one of {sorted(allowed)}")
        return normalized

    @field_validator("database_url")
    @classmethod
    def _validate_database_url(cls, value: str) -> str:
        if not value.startswith("postgresql"):
            raise ValueError("database_url must be a PostgreSQL URL (postgresql+psycopg://…)")
        return value

    @model_validator(mode="after")
    def _validate_production(self) -> Settings:
        if self.env.lower() != "production":
            return self

        problems: list[str] = []
        if (
            any(marker in self.jwt_secret for marker in _PLACEHOLDER_MARKERS)
            or len(self.jwt_secret) < 32
        ):
            problems.append("BITREX_JWT_SECRET must be a strong, non-placeholder secret")
        if any(marker in self.session_ip_hash_secret for marker in _PLACEHOLDER_MARKERS):
            problems.append("BITREX_SESSION_IP_HASH_SECRET must not be a placeholder")
        if not self.refresh_cookie_secure:
            problems.append("BITREX_REFRESH_COOKIE_SECURE must be true in production")
        if "*" in self.cors_origins:
            problems.append("BITREX_CORS_ORIGINS must not be a wildcard in production")
        if "localhost" in self.database_url or "127.0.0.1" in self.database_url:
            problems.append("BITREX_DATABASE_URL must not point at localhost in production")
        if problems:
            raise ValueError("; ".join(problems))
        return self

    @property
    def cors_origin_list(self) -> tuple[str, ...]:
        return tuple(origin.strip() for origin in self.cors_origins.split(",") if origin.strip())

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    def to_app_config(self) -> AppConfig:
        bps_denominator = Decimal(10000)
        return AppConfig(
            app_name=self.app_name,
            app_version=self.app_version,
            environment=self.env,
            settlement_asset=self.bootstrap_settlement_asset,
            initial_virtual_balance=self.bootstrap_initial_balance,
            trading_enabled=self.trading_enabled,
            slippage_bps=self.slippage_bps,
            market_data_max_staleness_seconds=self.market_data_max_staleness_seconds,
            default_trigger_by=self.default_trigger_by,
            access_token_ttl_seconds=self.access_token_ttl_seconds,
            refresh_token_ttl_days=self.refresh_token_ttl_days,
            session_absolute_ttl_days=self.session_absolute_ttl_days,
            idempotency_ttl_hours=self.idempotency_ttl_hours,
            maker_fee_rate=self.maker_fee_bps / bps_denominator,
            taker_fee_rate=self.taker_fee_bps / bps_denominator,
            maintenance_margin_rate=self.maintenance_margin_rate,
        )

    def simulation_price_map(self) -> dict[str, Decimal]:
        prices: dict[str, Decimal] = {}
        for entry in self.simulation_prices.split(","):
            if "=" not in entry:
                continue
            symbol, raw = entry.split("=", maxsplit=1)
            prices[symbol.strip().upper()] = Decimal(raw.strip())
        return prices


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
