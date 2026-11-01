"""Shared wire schemas and encoders.

* JSON field names are ``camelCase`` (``docs/API.md`` §1.1); requests reject unknown fields.
* Money, prices, quantities, fees and PnL are **decimal strings**, never JSON floats (§1.4).
* Timestamps are RFC 3339 UTC with millisecond precision and a ``Z`` suffix (§1.3).
* Collections use ``{ data, pagination }``; single resources are unwrapped (§3).
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer


def to_camel(name: str) -> str:
    head, *tail = name.split("_")
    return head + "".join(part.capitalize() for part in tail)


def encode_timestamp(value: datetime) -> str:
    moment = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def encode_decimal(value: Decimal) -> str:
    """Render a Decimal exactly, without exponent notation and without floating point."""

    text = format(value.normalize(), "f")
    return "0" if text in {"-0", "-0.0"} else text


class CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        frozen=True,
    )


class CamelRequest(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


Timestamp = Annotated[datetime, PlainSerializer(encode_timestamp, return_type=str)]
DecimalString = Annotated[Decimal, PlainSerializer(encode_decimal, return_type=str)]


class PaginationSchema(CamelModel):
    limit: int
    has_more: bool
    next_cursor: str | None


class PaginatedResponse[T](CamelModel):
    data: list[T]
    pagination: PaginationSchema


class ApiErrorDetailSchema(CamelModel):
    field: str | None = None
    issue: str


class ApiErrorBodySchema(CamelModel):
    code: str
    message: str
    details: list[ApiErrorDetailSchema] | None = None
    request_id: str
    timestamp: Timestamp


class ApiErrorResponseSchema(CamelModel):
    error: ApiErrorBodySchema
