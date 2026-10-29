# Backend tests

**Zero tests exist.** `pytest` is configured and collects nothing. That is the honest state of a
scaffold, not a passing suite.

## Layout

| Directory | Purpose | I/O |
| --- | --- | --- |
| `unit/` | Domain invariants, value objects, pure services, use cases with fake ports | none |
| `integration/` | Repositories, ledger, event store, constraints, concurrency | real PostgreSQL (`@pytest.mark.integration`) |
| `architecture/` | Import-boundary checks as tests | none |

## Rules

- No meaningless tests. A test that asserts nothing, or only asserts a mock was called, is not coverage.
- No `skip` left behind to make a run green.
- Integration tests use a real PostgreSQL database. Never SQLite — partial indexes, `NUMERIC` behavior,
  `TIMESTAMPTZ`, and immutability triggers are the things under test.
- Financial tests assert **exact decimal values**, not approximate floats.
- Immutability tests must attempt the forbidden operation and assert the database rejects it. Checking
  that application code did not call `update()` proves nothing about the database.
- Admin authorization is tested as a matrix over all admin routes: no token ⇒ `401`, user token ⇒ `403`.

## Required coverage before financial features ship

- Ledger entries are immutable; balances equal the fold of entries.
- Compensating entries restore a corrected balance.
- Concurrent ledger appends cannot lose an update.
- `Decimal` precision and rounding boundaries match ADR-008.
- Event appends are idempotent by key; a duplicate `event_id` is rejected.
- Liquidation and margin boundaries: at the threshold, just above, just below.
- Every `/api/admin/*` route enforces the admin role.

See `../AGENTS.md` §8 and `../../docs/ARCHITECTURE.md` §10.
