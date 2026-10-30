"""Application layer.

Reserved for use cases, commands and queries, application-owned ports (interfaces), DTOs, the
transaction boundary (``IUnitOfWork``), authorization/entitlement gate calls, and event dispatch.

Rules (enforced by ``python -m tools.check_architecture``):

- May import ``bitrex.domain``, ``bitrex.application``, the standard library, and Pydantic for DTO
  validation.
- Must not import ``bitrex.infrastructure`` or ``bitrex.presentation``, web frameworks, ORM/DB
  drivers, or HTTP clients.
- Never sees an HTTP request object, a status code, or an ORM session.

Nothing is implemented yet.
"""
