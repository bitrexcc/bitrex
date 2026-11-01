"""Virtual trading account: a ledger-backed container, never a stored balance."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class AccountStatus(StrEnum):
    ACTIVE = "ACTIVE"
    FROZEN = "FROZEN"


@dataclass(frozen=True, slots=True)
class Account:
    id: UUID
    user_id: UUID
    status: AccountStatus
    settlement_asset: str
    created_at: datetime
