"""Composition root (dependency injection wiring).

This is the **only** place in ``bitrex.presentation`` that may import ``bitrex.infrastructure``.
The architecture checker enforces that restriction (``backend/scripts/check_architecture.py``).

Responsibility: construct concrete adapters (repositories, event store, market data adapter, auth
adapter, entitlement adapter, clock, unit of work) and inject them into application use cases, then
expose the resulting dependencies to the routers.

Rules:

- Wiring builds objects; it does not make decisions.
- Nothing here may contain business logic or validation.
- Every dependency a router needs should arrive through a FastAPI dependency defined on top of this
  module, not by importing an adapter directly in a route module.

This package is intentionally empty: no adapters exist yet, so there is nothing to wire.
"""
