# Backend tests

**143 tests, all passing** (last run in this session: `143 passed in 1.47s`).

What that does *not* mean: there are no database tests, because there is no database schema yet.
Nothing here proves that a trading feature works, because no trading feature exists.

## Layout

| Directory | Purpose | I/O |
| --- | --- | --- |
| `unit/` | Domain invariants, value objects, pure services, use cases with fake ports, error envelope | none |
| `integration/` | HTTP surface over an in-process ASGI transport (no network, no DB) | none |
| `architecture/` | Import-boundary check as a test | none |
| `fakes/` | Deterministic doubles for every declared port, with shared contract tests | none |

## What is actually asserted

- `test_value_objects.py` — `float` is rejected, non-plain decimal literals are rejected,
  HALF_UP at 8/10 decimals, quantities never round **up**, `plain()` never emits exponent
  notation, `utc_iso()` is millisecond `Z`.
- `test_ledger.py` — balanced transactions only, ≥2 postings, unique ids, positive amounts,
  single currency, fold-derived balances, compensating entries that zero the original and carry
  `reverses_entry_id`, frozen entries, and no balance-mutation API.
- `test_events.py` — only documented event types/aggregates, `event_version ≥ 1`, UTC-aware
  `occurred_at`, required `correlation_id`, defensive payload copy, no persistence fields.
- `test_state_machine.py` — every legal transition, every illegal one, terminal states.
- `test_use_cases.py` — ledger fold, blocked-account rejection, entitlement called per feature key,
  flag update writing state + `admin_actions` + event in one unit of work, stale-version and
  reason-length rejection, fail-closed flag gate.
- `test_port_contracts.py` — the real adapters and the doubles satisfy the same clock/id contracts;
  duplicate idempotency/deduplication keys conflict; optimistic concurrency enforced.
- `test_error_registry.py` — the registry equals `docs/API.md` §3.2 exactly (31 codes and statuses).
- `test_error_handlers.py` — 500 bodies contain no exception message, stack trace, path or module
  name; envelope keys are exactly the documented five.
- `integration/test_api.py` — `GET /api/plans` matches `docs/API.md` §9.1 byte-for-byte,
  `X-Correlation-Id` echoed/generated/replaced, unknown query param ⇒ `400`, 404/405 mapping,
  and no undocumented endpoints (`/docs`, `/redoc`, `/openapi.json`, `/health`) are exposed.

## Rules

- No meaningless tests. A test that asserts nothing, or only asserts a mock was called, is not
  coverage. (Entitlement tests assert the call *and* the resulting behaviour, as ADR-018 requires.)
- No `skip` left behind to make a run green.
- Integration tests that need PostgreSQL must use a real PostgreSQL database. Never SQLite —
  partial indexes, `NUMERIC` behavior, `TIMESTAMPTZ`, and immutability triggers are the things
  under test. Docker and `psql` were unavailable in this environment, which is why no database
  test exists yet.
- Financial tests assert **exact decimal values**, not approximate floats.
- Immutability tests must attempt the forbidden operation and assert the database rejects it.
  Checking that application code did not call `update()` proves nothing about the database. The
  current test only proves the *dataclass* is frozen; the database-level test is still owed.
- Admin authorization is tested as a matrix over all admin routes: no token ⇒ `401`, user token ⇒
  `403`. Not possible yet: no auth and no admin route exist.

## Still owed before financial features ship

- Ledger entries rejected by the database on `UPDATE`/`DELETE`.
- Concurrent ledger appends cannot lose an update.
- Event appends idempotent by key at the database level; duplicate `event_id` rejected.
- Liquidation and margin boundaries: at the threshold, just above, just below.
- Every `/api/admin/*` route enforces the admin role.

See `../AGENTS.md` §8 and `../../docs/ARCHITECTURE.md` §10.
