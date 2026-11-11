"""Error-to-HTTP mapping (``docs/API.md`` section 3).

Only codes from the documented registry are ever returned. Bodies never contain stack traces, SQL,
file paths, dependency versions or secret values (``docs/SECURITY.md`` section 7).
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from bitrex.domain.exceptions import ERROR_REGISTRY, DomainError
from bitrex.presentation.schemas.errors import ErrorBody, ErrorEnvelope

_HTTP_TO_CODE: dict[int, str] = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    503: "SERVICE_UNAVAILABLE",
}

_FALLBACK_CORRELATION_ID = "unavailable"


def request_correlation_id(request: Request) -> str:
    return getattr(request.state, "correlation_id", _FALLBACK_CORRELATION_ID)


def error_response(
    *,
    code: str,
    message: str,
    details: list[dict[str, Any]],
    correlation_id: str,
) -> JSONResponse:
    status, retryable = ERROR_REGISTRY[code]
    envelope = ErrorEnvelope(
        error=ErrorBody(
            code=code,
            message=message,
            details=details,
            correlation_id=correlation_id,
            retryable=retryable,
        )
    )
    return JSONResponse(status_code=status, content=envelope.to_response_dict())


async def domain_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, DomainError):
        return await unhandled_error_handler(request, exc)
    return error_response(
        code=exc.code,
        message=exc.message,
        details=exc.details,
        correlation_id=request_correlation_id(request),
    )


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        return await unhandled_error_handler(request, exc)
    # Report every failure in one response (docs/API.md section 3.3), without leaking internals.
    details: list[dict[str, Any]] = []
    for item in exc.errors():
        location = ".".join(str(part) for part in item.get("loc", ()) if part != "body")
        details.append({"field": location or "body", "issue": "invalid"})
    return error_response(
        code="VALIDATION_ERROR",
        message="Request validation failed.",
        details=details,
        correlation_id=request_correlation_id(request),
    )


async def http_error_handler(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        return await unhandled_error_handler(request, exc)
    code = _HTTP_TO_CODE.get(exc.status_code, "INTERNAL_ERROR")
    return error_response(
        code=code,
        message=str(exc.detail) if exc.status_code < 500 else "Unexpected server error.",
        details=[],
        correlation_id=request_correlation_id(request),
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Fail closed: log the type server-side, return a generic body with no internals."""
    logging.getLogger("bitrex.errors").error(
        "unhandled.error",
        extra={
            "bitrex": {
                "correlation_id": request_correlation_id(request),
                "user_id": None,
                "fields": {"exceptionType": type(exc).__name__},
            }
        },
    )
    return error_response(
        code="INTERNAL_ERROR",
        message="Unexpected server error.",
        details=[],
        correlation_id=request_correlation_id(request),
    )
