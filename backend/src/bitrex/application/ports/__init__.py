"""Application-owned ports (interfaces) for external dependencies.

Each port requires: an explicit interface and documented contract; a deterministic test
implementation and a real implementation; contract tests both satisfy where practical; explicit
error/timeout/retry/idempotency semantics where remote; and documented transaction behaviour.

Planned ports (``docs/ARCHITECTURE.md`` §4): ``IMarketDataProvider``, ``IUserRepository``,
``IOrderRepository``, ``IPositionRepository``, ``ILedgerRepository``, ``IEventStore``,
``IAuthProvider``, ``IEntitlementService``, ``IFeatureFlagRepository``, ``IClock``, ``IUnitOfWork``.

No interfaces are defined yet — definitions must match real use cases, not speculation. A placeholder
production adapter that pretends to work is forbidden.
"""
