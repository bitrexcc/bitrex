"""Application settings.

Only environment variables already present in ``backend/.env.example`` are declared. No new env var
is introduced here: ``AGENTS.md`` section 1.3 forbids inventing one without a shared-contract
change.

Connection strings and signing keys are ``SecretStr`` so they cannot be printed by
``repr(settings)`` or a naive log line.

Values below are development placeholders that mirror ``.env.example``; real secrets are injected
at deploy time and never committed.
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_DATABASE_URL = "postgresql+asyncpg://bitrex:CHANGE_ME_LOCAL_ONLY@localhost:5432/bitrex_dev"
_DEV_AUTH_SECRET = "CHANGE_ME_GENERATE_A_RANDOM_48_BYTE_VALUE"  # noqa: S105 - placeholder


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="forbid",
    )

    app_name: str = "bitrex-api"
    app_env: str = "development"
    database_url: SecretStr = Field(default=SecretStr(_DEV_DATABASE_URL), exclude=True)
    auth_secret_key: SecretStr = Field(default=SecretStr(_DEV_AUTH_SECRET), exclude=True)
    auth_password_hash_algorithm: str = "argon2id"  # noqa: S105 - algorithm name, not a secret
    initial_virtual_balance: Decimal = Decimal("10000.00")
    market_data_provider: str = "simulated"
    default_plan_key: str = "free"

    @property
    def is_production(self) -> bool:
        return self.app_env.strip().lower() in {"production", "prod"}
