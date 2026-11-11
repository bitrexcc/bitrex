"""Domain layer.

Reserved for the business model: entities, value objects, domain events, domain exceptions,
policies/invariants, and pure domain services.

Rules (see backend/AGENTS.md section 3.1 and docs/ARCHITECTURE.md section 3):

- May import only ``bitrex.domain.*`` and the Python standard library.
- Must NOT import FastAPI, SQLAlchemy, Pydantic transport models, database drivers, HTTP clients,
  or exchange SDKs.
- No I/O. Time comes from an injected clock port, never from ``datetime.now()``.
- Money and quantities use ``Decimal``. Never ``float``.

Implemented today: ``exceptions``, ``value_objects``, ``ledger``, ``events``, ``state_machines``
and ``entities``. Trading/position/margin policies are absent until the gating ADRs are decided.
"""
