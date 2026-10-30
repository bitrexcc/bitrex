"""Presentation layer.

Reserved for the FastAPI application factory, routers grouped by API surface, request/response
schemas, authentication and authorization dependencies, error-to-HTTP mapping, and dependency
injection wiring.

Rules (enforced by ``python -m tools.check_architecture``):

- May import ``bitrex.domain``, ``bitrex.application``, ``bitrex.presentation``.
- ``bitrex.infrastructure`` may be imported **only** by modules under
  ``bitrex.presentation.composition`` (the composition root).
- No business logic, no financial arithmetic, no SQL, no direct repository access outside composition.

Nothing is implemented yet. There is no FastAPI app to run.
"""
