"""FastAPI application factory.

Deliberately minimal: ADR-004 requires all endpoints to live under ``/api/`` and forbids
undocumented ones, so the interactive ``/docs``, ``/redoc`` and ``/openapi.json`` surfaces are
disabled until routes exist and the OpenAPI mirror is generated. No streaming endpoint exists
(ADR-015, DECISION REQUIRED).
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from bitrex.domain.exceptions import DomainError
from bitrex.presentation.errors import (
    domain_error_handler,
    http_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from bitrex.presentation.middleware import CorrelationIdMiddleware
from bitrex.presentation.routers.plans import router as plans_router
from bitrex.presentation.wiring.container import Container, build_container


def create_app(container: Container | None = None) -> FastAPI:
    resolved = container or build_container()

    app = FastAPI(
        title="Bitrex API",
        version="0.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.container = resolved

    # Pure-ASGI middleware, so X-Correlation-Id is present even on 500 responses.
    app.add_middleware(CorrelationIdMiddleware, ids=resolved.ids)

    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    app.include_router(plans_router)
    return app
