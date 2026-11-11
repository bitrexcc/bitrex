"""Infrastructure layer.

Reserved for adapters that implement ports declared by the application/domain layers: PostgreSQL
repositories and persistence mappings, market data adapters, authentication adapters, entitlement
adapters, event persistence and replay support, and external integrations.

Rules (see backend/AGENTS.md section 3.3 and docs/ARCHITECTURE.md section 3):

- May import ``bitrex.domain.*``, ``bitrex.application.*``, ``bitrex.infrastructure.*``, the
  standard library, and third-party libraries.
- Must NOT import ``bitrex.presentation``.
- Adapters translate; they do not make business decisions.
- No ORM model may appear in a port signature.
- No fake adapters: if an adapter is not implemented, the class does not exist. A repository that
  silently returns empty results makes an unimplemented path look integrated.

Implemented today: ``config``, ``clock``, ``ids``, ``observability``, ``plans``. There is no
database adapter, no market-data adapter and no auth adapter yet: each is blocked by an unresolved
ADR or by the absent schema migration.
"""
