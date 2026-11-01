"""Cursor pagination (``docs/API.md`` §3).

Cursors are opaque to clients, scoped to an endpoint+filter fingerprint, and validated on decode. A
cursor issued for different filters fails with ``INVALID_CURSOR`` rather than silently returning a
different page.
"""

from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from bitrex.domain.errors import InvalidCursor, ValidationError

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


@dataclass(frozen=True, slots=True)
class Page[T]:
    items: list[T]
    limit: int
    has_more: bool
    next_cursor: str | None


def validate_limit(limit: int | None) -> int:
    if limit is None:
        return DEFAULT_LIMIT
    if limit < 1 or limit > MAX_LIMIT:
        raise ValidationError(f"limit must be between 1 and {MAX_LIMIT}.")
    return limit


def encode_cursor(**values: str) -> str:
    payload = json.dumps(values, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def decode_cursor(cursor: str, *, fingerprint: str) -> dict[str, str]:
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii"))
        payload = json.loads(raw)
    except (binascii.Error, ValueError, UnicodeEncodeError) as exc:
        raise InvalidCursor() from exc

    if not isinstance(payload, dict) or payload.get("f") != fingerprint:
        raise InvalidCursor("The cursor does not belong to this query.")
    return {str(key): str(value) for key, value in payload.items() if key != "f"}


def encode_time_cursor(sort_value: datetime, identifier: UUID, *, fingerprint: str) -> str:
    return encode_cursor(
        f=fingerprint,
        k=sort_value.astimezone(UTC).isoformat(),
        i=str(identifier),
    )


def decode_time_cursor(cursor: str, *, fingerprint: str) -> tuple[datetime, UUID]:
    values = decode_cursor(cursor, fingerprint=fingerprint)
    try:
        return datetime.fromisoformat(values["k"]), UUID(values["i"])
    except (KeyError, ValueError) as exc:
        raise InvalidCursor() from exc


def encode_sequence_cursor(sequence: int, *, fingerprint: str) -> str:
    return encode_cursor(f=fingerprint, s=str(sequence))


def decode_sequence_cursor(cursor: str, *, fingerprint: str) -> int:
    values = decode_cursor(cursor, fingerprint=fingerprint)
    try:
        return int(values["s"])
    except (KeyError, ValueError) as exc:
        raise InvalidCursor() from exc


def encode_text_cursor(value: str, identifier: UUID, *, fingerprint: str) -> str:
    return encode_cursor(f=fingerprint, k=value, i=str(identifier))


def decode_text_cursor(cursor: str, *, fingerprint: str) -> tuple[str, UUID]:
    values = decode_cursor(cursor, fingerprint=fingerprint)
    try:
        return values["k"], UUID(values["i"])
    except (KeyError, ValueError) as exc:
        raise InvalidCursor() from exc


def build_page[T](
    items: list[T],
    *,
    limit: int,
    cursor_of: Callable[[T], str],
) -> Page[T]:
    """Trim ``limit + 1`` fetched rows to a page and mint the next cursor."""

    has_more = len(items) > limit
    page_items = items[:limit]
    next_cursor = cursor_of(page_items[-1]) if has_more and page_items else None
    return Page(items=page_items, limit=limit, has_more=has_more, next_cursor=next_cursor)
