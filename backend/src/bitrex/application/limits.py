"""Proposed rate-limit and window numbers (``docs/SECURITY.md`` §5, ``docs/API.md`` §3).

These are policy constants, not security decisions: they are documented as PROPOSED and can be tuned
without changing any contract. Rate limiting never replaces authorization.
"""

from __future__ import annotations

LOGIN_IP_LIMIT = 5
LOGIN_IP_WINDOW_SECONDS = 60
LOGIN_EMAIL_LIMIT = 5
LOGIN_EMAIL_WINDOW_SECONDS = 60
REGISTER_IP_LIMIT = 3
REGISTER_IP_WINDOW_SECONDS = 3600
REFRESH_LIMIT = 30
REFRESH_WINDOW_SECONDS = 60
ORDER_LIMIT = 30
ORDER_WINDOW_SECONDS = 60

#: Bounded filter windows for history endpoints.
HISTORY_WINDOW_DAYS = 31
EVENT_WINDOW_DAYS = 7
STATS_DEFAULT_WINDOW_HOURS = 24
