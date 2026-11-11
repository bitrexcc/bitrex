"""Uniform error envelope (``docs/API.md`` sections 3.1 and 3.3)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict[str, Any]]
    correlation_id: str
    retryable: bool


class ErrorEnvelope(BaseModel):
    error: ErrorBody

    def to_response_dict(self) -> dict[str, Any]:
        """Emit the exact contract shape, including camelCase ``correlationId``."""
        return {
            "error": {
                "code": self.error.code,
                "message": self.error.message,
                "details": self.error.details,
                "correlationId": self.error.correlation_id,
                "retryable": self.error.retryable,
            }
        }
