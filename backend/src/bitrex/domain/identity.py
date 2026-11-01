"""Identity entities: users and durable role grants.

Identity holds security state only — never balances, positions, or plan information. Those are
separate concerns (ADR-0018) and separate tables.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class UserStatus(StrEnum):
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"
    SUSPENDED = "SUSPENDED"


class RoleCode(StrEnum):
    USER = "USER"
    ADMIN = "ADMIN"


@dataclass
class User:
    id: UUID
    email: str
    password_hash: str
    display_name: str
    status: UserStatus
    roles: tuple[RoleCode, ...]
    created_at: datetime
    updated_at: datetime
    last_active_at: datetime | None = None
    last_login_at: datetime | None = None
    blocked_at: datetime | None = None
    blocked_reason: str | None = None
    failed_login_count: int = 0
    version: int = 1

    @property
    def is_active(self) -> bool:
        return self.status is UserStatus.ACTIVE

    @property
    def is_admin(self) -> bool:
        return RoleCode.ADMIN in self.roles

    def block(self, reason: str, now: datetime) -> None:
        self.status = UserStatus.BLOCKED
        self.blocked_at = now
        self.blocked_reason = reason
        self.updated_at = now
        self.version += 1

    def unblock(self, now: datetime) -> None:
        self.status = UserStatus.ACTIVE
        self.blocked_at = None
        self.blocked_reason = None
        self.updated_at = now
        self.version += 1

    def register_successful_login(self, now: datetime) -> None:
        self.failed_login_count = 0
        self.last_login_at = now
        self.last_active_at = now
        self.updated_at = now

    def register_failed_login(self) -> None:
        self.failed_login_count += 1
