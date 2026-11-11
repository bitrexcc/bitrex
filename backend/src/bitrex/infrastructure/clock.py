"""The only production clock read in the codebase.

``backend/AGENTS.md`` section 3.1 forbids clock reads in Domain; ``occurred_at`` must come from an
injected ``IClock``. This is that implementation. Tests use the frozen double in ``tests/fakes``.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

from bitrex.application.ports import IClock


class SystemClock:
    """Wall-clock UTC. Implements ``IClock`` structurally (no inheritance required)."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def unix_ms(self) -> int:
        return time.time_ns() // 1_000_000


def assert_clock_contract(clock: IClock) -> None:
    """Shared contract assertion used by the clock contract tests."""
    moment = clock.now()
    if moment.tzinfo is None or moment.utcoffset() != UTC.utcoffset(None):
        raise AssertionError("IClock.now() must return a timezone-aware UTC datetime")
    if clock.unix_ms() <= 0:
        raise AssertionError("IClock.unix_ms() must be a positive epoch-millisecond value")
