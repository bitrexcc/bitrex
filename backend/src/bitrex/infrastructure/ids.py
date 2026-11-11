"""UUIDv7 identifier generation (``docs/API.md`` section 2.5, ADR-013 PROPOSED).

The timestamp comes exclusively from the injected ``IClock``; randomness comes from ``secrets``.
This lives in Infrastructure, not Domain, because Domain must not read a clock or generate ids.
"""

from __future__ import annotations

import secrets
import uuid

from bitrex.application.ports import IClock, IIdGenerator

_TIMESTAMP_BITS = 48
_TIMESTAMP_MASK = (1 << _TIMESTAMP_BITS) - 1


class Uuid7Generator:
    """Producer-generated, time-ordered opaque ids. Implements ``IIdGenerator``."""

    def __init__(self, clock: IClock) -> None:
        self._clock = clock

    def new_id(self) -> str:
        milliseconds = self._clock.unix_ms() & _TIMESTAMP_MASK
        rand_a = secrets.randbits(12)
        rand_b = secrets.randbits(62)
        # Layout: 48-bit ms | 4-bit version (7) | 12-bit rand_a | 2-bit variant | 62-bit rand_b.
        value = (milliseconds << 80) | (7 << 76) | (rand_a << 64) | (2 << 62) | rand_b
        # ``uuid.UUID(int=...)`` does not accept version=7 on Python 3.12/3.13, so the version
        # and variant bits are set directly in the integer above.
        return str(uuid.UUID(int=value))


def assert_id_contract(generator: IIdGenerator) -> None:
    """Shared contract assertion used by the id-generator contract tests."""
    first = uuid.UUID(generator.new_id())
    second = uuid.UUID(generator.new_id())
    if first.version != 7 or second.version != 7:
        raise AssertionError("IIdGenerator must produce UUIDv7 values")
    if first == second:
        raise AssertionError("IIdGenerator produced a duplicate id")
    # No strict monotonicity claim: with a frozen clock the random bits decide the order, and
    # ADR-013 only asks for time-ordered ids for index locality, not a total order.
