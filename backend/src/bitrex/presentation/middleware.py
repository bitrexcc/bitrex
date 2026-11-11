"""Correlation-ID middleware (``docs/API.md`` section 2.13).

Implemented as pure ASGI middleware rather than ``BaseHTTPMiddleware`` so that the header is
echoed on **every** response, including 500s produced by the outermost error middleware.

The client-supplied value is validated before use (``AGENTS.md`` section 7.4): a malformed or
oversized value is replaced with a backend-generated id, and is never reflected into a log or error
body unchecked.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from typing import Any

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bitrex.application.ports import IIdGenerator

CORRELATION_HEADER = "X-Correlation-Id"
_CORRELATION_HEADER_BYTES = b"x-correlation-id"
_CID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_FALLBACK_CORRELATION_ID = "unavailable"


def correlation_id_from_scope(scope: Scope) -> str | None:
    headers: Iterable[tuple[bytes, bytes]] = scope.get("headers", [])
    for key, value in headers:
        if key.lower() == _CORRELATION_HEADER_BYTES:
            candidate: str = value.decode("latin-1")
            if _CID_PATTERN.fullmatch(candidate):
                return candidate
    return None


class CorrelationIdMiddleware:
    def __init__(self, app: ASGIApp, *, ids: IIdGenerator) -> None:
        self.app = app
        self._ids = ids

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        correlation_id = correlation_id_from_scope(scope) or self._ids.new_id()
        state: dict[str, Any] = dict(scope.get("state", {}))
        state["correlation_id"] = correlation_id
        scope["state"] = state

        method = scope.get("method", "")
        path = scope.get("path", "")

        async def send_with_correlation(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers[CORRELATION_HEADER] = correlation_id
                logging.getLogger("bitrex.http").info(
                    "http.request",
                    extra={
                        "bitrex": {
                            "correlation_id": correlation_id,
                            "user_id": None,
                            "fields": {
                                "method": method,
                                "path": path,
                                "status": message.get("status"),
                            },
                        }
                    },
                )
            await send(message)

        await self.app(scope, receive, send_with_correlation)
