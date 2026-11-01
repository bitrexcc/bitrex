"""Idempotency-Key handling (ADR-0019).

Keys are scoped per user + route (+ path parameters, folded into ``route`` by presentation). The same
key with the same request body replays the stored response; the same key with a different body returns
``409 IDEMPOTENCY_KEY_REUSED`` and never re-executes the original attempt.

Replay never bypasses authorization or entitlement checks: presentation still authenticates and
authorizes the caller before consulting the record.
"""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta
from typing import Any
from uuid import UUID

from bitrex.application.config import AppConfig
from bitrex.application.ports.clock import IClock, IIdGenerator
from bitrex.application.ports.repositories import IUnitOfWork
from bitrex.domain.errors import IdempotencyKeyReused, ValidationError
from bitrex.domain.operations import IdempotencyRecord

MIN_KEY_LENGTH = 8
MAX_KEY_LENGTH = 128


def validate_key(key: str | None) -> str:
    if key is None:
        raise ValidationError("The Idempotency-Key header is required for this endpoint.")
    value = key.strip()
    if not MIN_KEY_LENGTH <= len(value) <= MAX_KEY_LENGTH:
        raise ValidationError(
            f"Idempotency-Key must be between {MIN_KEY_LENGTH} and {MAX_KEY_LENGTH} characters."
        )
    return value


def request_fingerprint(body: Any) -> str:
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class IdempotencyService:
    def __init__(
        self, *, uow: IUnitOfWork, clock: IClock, ids: IIdGenerator, config: AppConfig
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids
        self._config = config

    def find(
        self, *, user_id: UUID, route: str, key: str, request_hash: str
    ) -> IdempotencyRecord | None:
        record = self._uow.idempotency.get(user_id=user_id, route=route, key=key)
        if record is None:
            return None
        if record.expires_at <= self._clock.now():
            return None
        if record.request_hash != request_hash:
            raise IdempotencyKeyReused()
        return record

    def store(
        self,
        *,
        user_id: UUID,
        route: str,
        key: str,
        request_hash: str,
        status_code: int,
        response_body: dict[str, Any],
    ) -> None:
        now = self._clock.now()
        self._uow.idempotency.add(
            IdempotencyRecord(
                id=self._ids.new_id(),
                user_id=user_id,
                route=route,
                key=key,
                request_hash=request_hash,
                status_code=status_code,
                response_body=response_body,
                created_at=now,
                expires_at=now + timedelta(hours=self._config.idempotency_ttl_hours),
            )
        )
