"""Application layer.

Reserved for use cases, commands/queries, application-owned ports (interfaces), DTOs, and
transaction and orchestration boundaries.

Rules (see backend/AGENTS.md section 3.2 and docs/ARCHITECTURE.md section 3):

- May import ``bitrex.domain.*``, ``bitrex.application.*``, and the standard library.
- Must NOT import ``bitrex.infrastructure`` or ``bitrex.presentation``, nor FastAPI, SQLAlchemy ORM
  models, database drivers, or HTTP clients.
- Ports are declared here and implemented in ``bitrex.infrastructure``.
- Premium-capable use cases must call ``IEntitlementService.check(user_id, feature_key)``.
- A use case owns exactly one unit of work; events are appended in the same transaction.

Implemented today: ``ports``, ``dto``, and the use cases in ``use_cases``. Trading use cases are
absent until the gating ADRs are decided.
"""
