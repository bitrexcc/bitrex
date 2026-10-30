"""Domain layer.

Reserved for entities, value objects (money, quantity, price, leverage), domain events, domain
exceptions, policies and invariants, and pure domain services — including all financial arithmetic.

Rules (enforced by ``python -m tools.check_architecture``):

- May import ``bitrex.domain`` and the Python standard library only.
- Must not import FastAPI, SQLAlchemy, Alembic, Pydantic, database drivers, HTTP clients, or any
  external SDK.
- Must not read the environment, open connections, read the clock directly, or perform I/O.

Nothing is implemented yet. Do not add code here until the corresponding decision in
``docs/DECISIONS.md`` is resolved and ``docs/API.md`` describes the behaviour.
"""
