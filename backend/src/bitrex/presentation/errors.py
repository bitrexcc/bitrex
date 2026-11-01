"""Exception → HTTP status and the single documented error envelope.

Clients branch on ``error.code`` from the registry in ``docs/API.md`` §2.1; the mapping from a stable
code to an HTTP status lives here and nowhere else. Unexpected failures never leak internals.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from bitrex.domain.errors import DomainError, ValidationError
from bitrex.presentation.schemas.common import encode_timestamp

logger = logging.getLogger("bitrex.errors")

STATUS_BY_CODE: dict[str, int] = {
    "VALIDATION_ERROR": 400,
    "INVALID_CURSOR": 400,
    "UNAUTHENTICATED": 401,
    "INVALID_CREDENTIALS": 401,
    "TOKEN_EXPIRED": 401,
    "INVALID_TOKEN": 401,
    "FORBIDDEN": 403,
    "ADMIN_REQUIRED": 403,
    "ACCOUNT_BLOCKED": 403,
    "FEATURE_NOT_AVAILABLE": 403,
    "NOT_FOUND": 404,
    "EMAIL_ALREADY_REGISTERED": 409,
    "IDEMPOTENCY_KEY_REUSED": 409,
    "DUPLICATE_CLIENT_ORDER_ID": 409,
    "ORDER_NOT_CANCELABLE": 409,
    "POSITION_NOT_OPEN": 409,
    "MARKET_CLOSED": 409,
    "INSUFFICIENT_MARGIN": 422,
    "INVALID_LEVERAGE": 422,
    "PRECISION_VIOLATION": 422,
    "BELOW_MIN_NOTIONAL": 422,
    "RISK_LIMIT_EXCEEDED": 422,
    "ORDER_WOULD_BE_INVALID": 422,
    "RATE_LIMITED": 429,
    "INTERNAL_ERROR": 500,
    "MARKET_DATA_UNAVAILABLE": 503,
    "MARKET_DATA_STALE": 503,
    "SERVICE_UNAVAILABLE": 503,
}


def error_response(
    *,
    code: str,
    message: str,
    request_id: str,
    status: int,
    details: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = {
        "error": {
            "code": code,
            "message": message,
            "details": details or None,
            "requestId": request_id,
            "timestamp": encode_timestamp(datetime.now(UTC)),
        }
    }
    return JSONResponse(status_code=status, content=body, headers=headers)


def request_id_of(request: Request) -> str:
    return str(getattr(request.state, "request_id", "") or "")


def install_error_handlers(app: FastAPI, *, uow_factory: Any = None) -> None:
    @app.exception_handler(DomainError)
    async def _domain_error(request: Request, exc: DomainError) -> JSONResponse:
        status = STATUS_BY_CODE.get(exc.code, 500)
        headers: dict[str, str] = {}
        if exc.code == "RATE_LIMITED":
            retry_after = getattr(exc, "retry_after_seconds", 60)
            headers["Retry-After"] = str(retry_after)
        if exc.code in {"SERVICE_UNAVAILABLE", "MARKET_DATA_UNAVAILABLE", "MARKET_DATA_STALE"}:
            headers.setdefault("Retry-After", "5")
        details = [{"field": detail.field, "issue": detail.issue} for detail in exc.details] or None
        return error_response(
            code=exc.code,
            message=exc.message,
            request_id=request_id_of(request),
            status=status,
            details=details,
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(part) for part in error.get("loc", ())[1:]) or None,
                "issue": str(error.get("msg", "invalid value")),
            }
            for error in exc.errors()
        ]
        return error_response(
            code="VALIDATION_ERROR",
            message="The request is invalid.",
            request_id=request_id_of(request),
            status=400,
            details=details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {
            401: "UNAUTHENTICATED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "VALIDATION_ERROR",
            429: "RATE_LIMITED",
        }.get(exc.status_code, "INTERNAL_ERROR")
        return error_response(
            code=code,
            message=str(exc.detail) if exc.status_code < 500 else "An unexpected error occurred.",
            request_id=request_id_of(request),
            status=exc.status_code,
        )

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error while processing %s %s", request.method, request.url.path)
        if uow_factory is not None:
            _record_error(request, exc, uow_factory)
        return error_response(
            code="INTERNAL_ERROR",
            message="An unexpected error occurred.",
            request_id=request_id_of(request),
            status=500,
        )


def _record_error(request: Request, exc: Exception, uow_factory: Any) -> None:
    """Persist a redacted error record. Best effort: never mask the original failure."""

    from bitrex.application.services.error_service import ErrorService
    from bitrex.domain.operations import ErrorSeverity

    try:
        container = request.app.state.container
        with uow_factory() as uow:
            service = ErrorService(uow=uow, clock=container.clock, ids=container.ids)
            service.record(
                severity=ErrorSeverity.ERROR,
                message=f"{type(exc).__name__}: {exc}",
                error_code="INTERNAL_ERROR",
                request_id=request_id_of(request),
                metadata={"path": request.url.path, "method": request.method},
                source="http",
            )
            uow.commit()
    except Exception:  # pragma: no cover - logging must never raise into the handler
        logger.exception("failed to persist an error record")


def validation_error(message: str, field: str | None = None) -> ValidationError:
    from bitrex.domain.errors import ErrorDetail

    return ValidationError(message, details=(ErrorDetail(field, message),))
