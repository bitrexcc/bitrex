"""Infrastructure layer.

Reserved for adapters implementing application/domain ports: SQLAlchemy persistence and
repositories, unit of work, event store, ledger persistence, market-data provider adapters,
authentication (password hashing, token issuance), entitlement and feature-flag implementations,
logging/redaction utilities, and external integration clients.

Rules (enforced by ``python -m tools.check_architecture``):

- May import ``bitrex.domain``, ``bitrex.application``, ``bitrex.infrastructure``, and third-party
  libraries — but no web framework (FastAPI/Starlette/uvicorn).
- Must not be imported by ``domain`` or ``application``.
- Business rules stay in domain/application; adapters translate, persist, and transport.

Nothing is implemented yet. No adapter may claim to work before it does.
"""
