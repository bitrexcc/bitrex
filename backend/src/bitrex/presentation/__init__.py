"""Presentation layer.

Reserved for the FastAPI application setup, API routes under ``/api/``, request/response schemas,
authentication and authorization dependencies, error-to-HTTP mapping, and dependency injection
wiring.

Rules (see backend/AGENTS.md section 3.4 and docs/ARCHITECTURE.md section 3):

- May import ``bitrex.application.*``, ``bitrex.domain.*`` (read-only, for error mapping and
  serialization), ``bitrex.presentation.*``, FastAPI, and third-party libraries.
- May import ``bitrex.infrastructure`` ONLY inside ``bitrex.presentation.wiring`` (the composition
  root). The architecture checker enforces this.
- Handlers contain no business logic: validate input, call one use case, map the result or error.
- Every ``/api/admin/`` route must enforce the admin role as a dependency. Hiding a route in the
  frontend is not authorization.

Implemented today: the app factory, correlation-ID middleware, the error envelope, and
``GET /api/plans``. No other route is wired: every remaining documented endpoint is gated by an
unresolved ADR.
"""
