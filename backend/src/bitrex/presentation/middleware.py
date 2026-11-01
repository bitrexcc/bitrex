"""HTTP middleware: correlation ids, security headers, structured access logging, strict queries.

Unknown query parameters are rejected with ``400 VALIDATION_ERROR`` (``docs/API.md`` §1.1), matching the
request-body strictness. The check is implemented as an ``APIRoute`` so every documented route gets it
without per-handler code.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.routing import APIRoute
from starlette.datastructures import QueryParams

from bitrex.domain.errors import ValidationError

logger = logging.getLogger("bitrex.http")

REQUEST_ID_HEADER = "X-Request-Id"


async def request_context_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    incoming = request.headers.get(REQUEST_ID_HEADER)
    request_id = incoming if incoming and len(incoming) <= 128 else str(uuid.uuid4())
    request.state.request_id = request_id

    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    response.headers[REQUEST_ID_HEADER] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api") and request.method != "OPTIONS":
        # Authenticated responses carry personal data; intermediaries must not cache them.
        response.headers.setdefault("Cache-Control", "no-store")

    logger.info(
        "request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": elapsed_ms,
            "user_id": getattr(request.state, "user_id", None),
        },
    )
    return response


class StrictQueryRoute(APIRoute):
    """Reject query parameters that the endpoint does not declare."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handler = super().get_route_handler()
        allowed = self._query_names_with_prefixes()
        if allowed is None:
            return handler

        async def strict_handler(request: Request) -> Response:
            unknown = [name for name in QueryParams(request.url.query) if name not in allowed]
            if unknown:
                raise ValidationError(
                    f"Unknown query parameter(s): {', '.join(sorted(set(unknown)))}."
                )
            return await handler(request)

        return strict_handler

    def _query_names_with_prefixes(self) -> set[str] | None:
        dependant = getattr(self, "dependant", None)
        if dependant is None:
            return None

        names: set[str] = set()
        stack: list[Any] = [dependant]
        while stack:
            current = stack.pop()
            for param in getattr(current, "query_params", []):
                alias = getattr(param, "alias", None) or getattr(param, "name", None)
                if alias:
                    names.add(str(alias))
            stack.extend(getattr(current, "dependencies", []) or [])
        return names


def install_middleware(app: FastAPI) -> None:
    app.middleware("http")(request_context_middleware)
