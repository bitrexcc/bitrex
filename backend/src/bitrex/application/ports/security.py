"""Authentication primitives behind ports: password hashing, token issuance, rate limiting."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AccessTokenClaims:
    user_id: UUID
    session_id: UUID
    roles: tuple[str, ...]
    token_id: str
    expires_at_epoch: int


class IPasswordHasher(Protocol):
    """Memory-hard hashing (Argon2id). Never stores or logs plaintext."""

    def hash(self, password: str) -> str: ...

    def verify(self, password: str, password_hash: str) -> bool: ...

    def needs_rehash(self, password_hash: str) -> bool: ...

    def hash_dummy(self) -> str:
        """A precomputed hash used to keep login timing uniform for unknown emails."""
        ...


class ITokenService(Protocol):
    """Access-token issuance/verification and opaque refresh-token generation."""

    @property
    def access_token_ttl_seconds(self) -> int: ...

    def issue_access_token(
        self,
        *,
        user_id: UUID,
        session_id: UUID,
        roles: tuple[str, ...],
        now_epoch: int,
    ) -> tuple[str, int]: ...

    def decode_access_token(self, token: str, *, now_epoch: int) -> AccessTokenClaims: ...

    def new_refresh_token(self) -> str: ...

    def hash_refresh_token(self, token: str) -> str: ...


class IIpHasher(Protocol):
    """Hash a client IP for session metadata (privacy: raw IPs are not stored)."""

    def hash_ip(self, ip_address: str | None) -> str | None: ...


class IRateLimiter(Protocol):
    """Fixed-window limiter. Infrastructure concern; never used as authorization."""

    def check(self, *, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        """Return ``(allowed, retry_after_seconds)``."""
        ...
