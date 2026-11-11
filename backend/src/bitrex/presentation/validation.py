"""Strict query-parameter validation (``docs/API.md`` section 2.10).

Unknown parameters are rejected with ``UNKNOWN_QUERY_PARAMETER`` rather than silently ignored,
because silent ignoring hides client bugs.
"""

from __future__ import annotations

from fastapi import Request

from bitrex.domain.exceptions import UnknownQueryParameter


def ensure_known_query_params(request: Request, allowed: frozenset[str]) -> None:
    unknown = sorted(set(request.query_params) - set(allowed))
    if unknown:
        raise UnknownQueryParameter(
            "An undocumented query parameter was supplied.",
            details=[{"field": name, "issue": "unknown_query_parameter"} for name in unknown],
        )
