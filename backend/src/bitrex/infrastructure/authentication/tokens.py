"""JWT access tokens and opaque refresh tokens (ADR-0005 proposed model).

* Access token: short-lived HS256 JWT with ``sub`` (user), ``sid`` (session), ``roles``, ``jti``,
  ``iss``, ``aud``, ``iat`` and ``exp``; every claim is validated on every request.
* Refresh token: 256 bits of ``secrets`` randomness, delivered only as an HttpOnly cookie, stored
  server-side as a SHA-256 hash. The raw value is never persisted or logged.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt

from bitrex.application.ports.security import AccessTokenClaims
from bitrex.domain.errors import InvalidToken, TokenExpired
from bitrex.infrastructure.configuration.settings import Settings


class JwtTokenService:
    def __init__(self, settings: Settings) -> None:
        self._secret = settings.jwt_secret
        self._algorithm = settings.jwt_algorithm
        self._issuer = settings.jwt_issuer
        self._audience = settings.jwt_audience
        self._ttl = settings.access_token_ttl_seconds

    @property
    def access_token_ttl_seconds(self) -> int:
        return self._ttl

    def issue_access_token(
        self,
        *,
        user_id: UUID,
        session_id: UUID,
        roles: tuple[str, ...],
        now_epoch: int,
    ) -> tuple[str, int]:
        expires_at = now_epoch + self._ttl
        payload = {
            "sub": str(user_id),
            "sid": str(session_id),
            "roles": list(roles),
            "jti": secrets.token_hex(16),
            "iss": self._issuer,
            "aud": self._audience,
            "iat": now_epoch,
            "exp": expires_at,
        }
        token = jwt.encode(payload, self._secret, algorithm=self._algorithm)
        return token, self._ttl

    def decode_access_token(self, token: str, *, now_epoch: int) -> AccessTokenClaims:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "sid", "iss", "aud"]},
                leeway=0,
            )
        except jwt.ExpiredSignatureError as exc:
            raise TokenExpired() from exc
        except jwt.PyJWTError as exc:
            raise InvalidToken() from exc

        try:
            return AccessTokenClaims(
                user_id=UUID(str(payload["sub"])),
                session_id=UUID(str(payload["sid"])),
                roles=tuple(str(role) for role in payload.get("roles", [])),
                token_id=str(payload.get("jti", "")),
                expires_at_epoch=int(payload["exp"]),
            )
        except (KeyError, ValueError) as exc:
            raise InvalidToken() from exc

    def new_refresh_token(self) -> str:
        return secrets.token_urlsafe(32)

    def hash_refresh_token(self, token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()


def now_epoch() -> int:
    return int(datetime.now(UTC).timestamp())


def refresh_expiry(days: int, now: datetime) -> datetime:
    return now + timedelta(days=days)
