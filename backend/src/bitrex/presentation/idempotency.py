"""Idempotency-Key plumbing for money-adjacent mutations (ADR-0019).

The stored response is replayed byte-for-byte with ``Idempotent-Replay: true``. Authorization and
entitlement checks still run on replay: presentation authenticates the caller before consulting a
stored response, and never trusts a stored body as an authorization decision.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi.responses import JSONResponse

from bitrex.application.services.idempotency_service import (
    IdempotencyService,
    request_fingerprint,
    validate_key,
)
from bitrex.domain.errors import IdempotencyKeyReused, ValidationError


@dataclass(frozen=True, slots=True)
class IdempotentRequest:
    key: str
    route: str
    user_id: UUID
    request_hash: str


def build_idempotency(
    *,
    header_value: str | None,
    user_id: UUID,
    route: str,
    body: Mapping[str, Any] | None,
) -> IdempotentRequest:
    key = validate_key(header_value)
    return IdempotentRequest(
        key=key,
        route=route,
        user_id=user_id,
        request_hash=request_fingerprint(dict(body) if body is not None else {}),
    )


def replay(
    request: IdempotentRequest,
    service: IdempotencyService,
    uow: Any,
) -> JSONResponse | None:
    record = service.find(
        user_id=request.user_id,
        route=request.route,
        key=request.key,
        request_hash=request.request_hash,
    )
    if record is None:
        return None
    if record.response_body is None:  # pragma: no cover - stored responses are always present
        raise IdempotencyKeyReused()
    uow.rollback()
    return JSONResponse(
        status_code=record.status_code,
        content=record.response_body,
        headers={"Idempotent-Replay": "true"},
    )


def remember(
    *,
    request: IdempotentRequest,
    service: IdempotencyService,
    status_code: int,
    payload: dict[str, Any],
) -> None:
    service.store(
        user_id=request.user_id,
        route=request.route,
        key=request.key,
        request_hash=request.request_hash,
        status_code=status_code,
        response_body=payload,
    )


def require_header_or_reject(header_value: str | None) -> str:
    if not header_value:
        raise ValidationError("The Idempotency-Key header is required for this endpoint.")
    return header_value
