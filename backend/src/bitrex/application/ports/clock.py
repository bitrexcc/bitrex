"""Time and identity generation ports.

Domain and application code never call ``datetime.now()`` or ``uuid4()`` directly: time and identity
are injectable so simulations are reproducible under a frozen clock (``docs/ARCHITECTURE.md`` §9).
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol
from uuid import UUID


class IClock(Protocol):
    """Wall-clock source. Implementations must return timezone-aware UTC datetimes."""

    def now(self) -> datetime: ...


class IIdGenerator(Protocol):
    """Opaque identifier factory (UUID v4 in production)."""

    def new_id(self) -> UUID: ...
