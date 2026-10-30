# Architecture

Status: **design document for a scaffold-only repository.** Nothing described here is implemented.
Where a rule is not yet decided, it is marked **PROPOSED — DECISION REQUIRED** and tracked in
[`DECISIONS.md`](DECISIONS.md). The API surface is defined in [`API.md`](API.md); the schema in
[`DATABASE.md`](DATABASE.md).

---

## 1. System context

```text
            ┌──────────────────────────────┐
            │  Browser (Next.js App Router)│
            │  presentation only           │
            └──────────────┬───────────────┘
                           │ REST/JSON over /api (Bearer access token)
                           ▼
            ┌──────────────────────────────┐        ┌─────────────────────────┐
            │  FastAPI backend             │───────▶│  Market data provider   │
            │  the sole authority for      │  port  │  (undecided; adapter)   │
            │  auth, money, risk, state    │        └─────────────────────────┘
            └──────────────┬───────────────┘
                           │ SQLAlchemy 2 + Alembic
                           ▼
            ┌──────────────────────────────┐
            │  PostgreSQL                  │
            │  ledger, events, trading,    │
            │  identity, entitlements      │
            └──────────────────────────────┘
```

Components:

| Component | Responsibility | Must not |
| --- | --- | --- |
| Frontend (`frontend/`) | Render documented API data, collect input, present loading/empty/error states | Compute financial values, hold authoritative state, access a database, call undocumented endpoints |
| Backend (`backend/`) | Authoritative authentication, authorization, trading state, ledger, risk, events, entitlements | Trust client-supplied financial values or role claims; couple domain logic to frameworks |
| PostgreSQL | Durable system of record: append-only ledger and event log, trading state, identity, plans/flags | Be bypassed by the frontend; host business rules as triggers that duplicate application policy |
| Market data provider | Price and instrument snapshots behind a port | Be imported anywhere outside an infrastructure adapter |
| Clock | Wall-clock source behind a port | Be read directly inside domain or application code |

Single backend, single database, one deployable web app. No message broker, cache, search cluster, or
additional service is part of this design. If one becomes necessary it enters through
[`DECISIONS.md`](DECISIONS.md), never by quiet introduction.

---

## 2. Backend layers

```text
presentation ──▶ application ──▶ domain
       │                ▲
       │                │ implements ports
       └──▶ composition root ──▶ infrastructure ──▶ domain / application abstractions
```

| Layer | Purpose | May import |
| --- | --- | --- |
| `bitrex.domain` | Entities, value objects, domain events, domain exceptions, policies/invariants, pure domain services | `bitrex.domain.*`, Python standard library |
| `bitrex.application` | Use cases, commands/queries, ports (interfaces), DTOs, transaction/orchestration boundaries | `bitrex.domain.*`, `bitrex.application.*`, standard library, Pydantic for DTO validation |
| `bitrex.infrastructure` | Persistence mappings and repositories, event store, market-data/auth/entitlement adapters, external integrations | `bitrex.domain.*`, `bitrex.application.*`, `bitrex.infrastructure.*`, third-party clients |
| `bitrex.presentation` | FastAPI app, routes, request/response schemas, auth dependencies, error mapping, DI wiring | `bitrex.domain.*`, `bitrex.application.*`, `bitrex.presentation.*` — plus `bitrex.infrastructure.*` **only** inside `bitrex.presentation.composition` |

### Dependency matrix

| From ↓ / To → | Domain | Application | Infrastructure | Presentation |
| --- | --- | --- | --- | --- |
| **Domain** | ✅ | ❌ | ❌ | ❌ |
| **Application** | ✅ | ✅ | ❌ | ❌ |
| **Infrastructure** | ✅ | ✅ | ✅ | ❌ |
| **Presentation** | ✅ | ✅ | ⚠️ composition root only | ✅ |

Notes:

- Application depends on **abstractions it owns**, never on `infrastructure`.
- Presentation depends on infrastructure in exactly one place: the composition root that constructs
  concrete adapters and injects them into use cases. Route modules and schemas must not import
  infrastructure.
- Domain may not import from `application`, even for exceptions. Shared primitives live in domain.
- `backend/tools/check_architecture.py` enforces this matrix and a forbidden-import list per layer
  (see §3); it is the executable form of the table above.

### Hard rules

- No framework leakage into domain: no FastAPI, SQLAlchemy, Alembic, DB drivers, HTTP clients,
  Pydantic models, or external SDKs.
- Application code never sees `Request`, `Response`, `Depends`, HTTP status codes, or ORM sessions.
  It receives typed commands/queries and returns DTOs or domain results.
- Routes contain no business logic: validate → build command → call use case → map result/errors.
- Financial arithmetic lives in domain (pure functions/value objects) and is orchestrated by
  application. Never in a route, never in a React component.
- Transaction boundaries are owned by application via `IUnitOfWork`; repositories do not commit.

---

## 3. Module layout

```text
backend/src/bitrex/
├── domain/            # pure; no I/O
│   ├── events/        # event envelope types and event definitions
│   ├── money/         # Decimal-based value objects, quantisation policies  (future)
│   ├── trading/       # orders, fills, positions, instruments              (future)
│   ├── ledger/        # accounts, entries, invariants                      (future)
│   └── errors.py
├── application/
│   ├── ports/         # IMarketDataProvider, IUserRepository, ..., IUnitOfWork
│   ├── use_cases/     # one module per use case                            (future)
│   └── dto/
├── infrastructure/
│   ├── db/            # SQLAlchemy models, session/uow, repositories       (future)
│   ├── market_data/   # provider adapters                                  (future)
│   ├── auth/          # password hashing, token issuance                   (future)
│   └── entitlements/  # entitlement service implementation                 (future)
└── presentation/
    ├── api/           # routers grouped by API surface                     (future)
    ├── schemas/       # Pydantic request/response models                   (future)
    ├── errors.py      # exception → error-code/HTTP mapping
    ├── dependencies.py
    ├── composition.py # the only module allowed to import infrastructure
    └── app.py         # FastAPI application factory
```

Placeholders in this scaffold are empty (docstrings only). They exist to lock the boundaries, not to
hint at implementations.

### Automated architecture checks

`python -m tools.check_architecture` (from `backend/`) parses the AST of every module under
`src/bitrex/` and fails on:

1. an import edge the matrix forbids;
2. a third-party import a layer forbids (domain: any non-stdlib module other than `typing`,
   `dataclasses`, `decimal`, `datetime`, `enum`, `uuid`, `collections`, `abc`, `math`, `functools`,
   `itertools`, `typing_extensions`; application: `fastapi`, `sqlalchemy`, `alembic`, DB drivers,
   HTTP clients; presentation: ORM/DB drivers);
3. `from __future__` re-exports or `importlib` string imports that would bypass the check — these are
   reported for manual review rather than guessed at.

It is intentionally dependency-free (stdlib only) so it runs before the environment is installed.
As the codebase grows: keep the rule list in `backend/tools/architecture_rules.py`, add violations to
the fixture test `backend/tests/test_architecture_rules.py`, and treat a broken boundary as a
blocking defect rather than a style nit. Do **not** replace it with a directory-name assertion.

---

## 4. Ports and adapters

Every external dependency is reached through a port owned by the application layer (or domain, for
pure time/ID generation). Infrastructure provides implementations; presentation wires them at the
composition root.

Each port requires:

- an explicit interface and documented contract (inputs, outputs, error modes, side effects);
- at least two implementations: a deterministic in-memory/test double **and** a real one;
- a shared contract test suite both implementations must satisfy where practical;
- explicit timeout, retry, and idempotency behaviour where the dependency is remote;
- documented transactional expectations (does it flush? commit? participate in the caller's unit of
  work?).

| Port | Contract summary | Deterministic implementation | Real implementation |
| --- | --- | --- | --- |
| `IMarketDataProvider` | Instrument catalogue, latest price/mark price snapshot, staleness indicator, market status | Fixed/replay provider fed from recorded snapshots | **Not chosen** (ADR-0020) |
| `IUserRepository` | Load/persist users, uniqueness on email, status transitions | In-memory repository | SQLAlchemy/PostgreSQL |
| `IOrderRepository` | Persist orders, status transitions, idempotency-key lookup, paginated queries | In-memory | SQLAlchemy/PostgreSQL |
| `IPositionRepository` | Persist positions, load open positions per user/instrument, optimistic versioning | In-memory | SQLAlchemy/PostgreSQL |
| `ILedgerRepository` | Append entries, read balances/entries, enforce zero-sum per transaction | In-memory | SQLAlchemy/PostgreSQL |
| `IEventStore` | Append events with per-aggregate version, read by aggregate/global sequence | In-memory list | PostgreSQL `events` table |
| `IAuthProvider` | Password hash/verify, access-token issue/verify, refresh rotation/revocation | Fake with deterministic tokens | Argon2id + JWT/opaque tokens (ADR-0005) |
| `IEntitlementService` | `check(userId, featureKey) → EntitlementDecision` | Always-allow / table-driven fake | DB-backed plan/flag resolution (ADR-0018) |
| `IFeatureFlagRepository` | Read flag state with safe defaults, audit changes | In-memory map | PostgreSQL `feature_flags` |
| `IClock` | `now() → datetime` in UTC | Frozen clock, manually advanced | System UTC clock |
| `IUnitOfWork` | Transaction scope, repository accessors, commit/rollback, event flush | In-memory transactional fake | SQLAlchemy session |

**Deferred adapters must not pretend to work.** No placeholder production adapter may claim success,
return fabricated prices, or silently no-op a write. Until a real adapter exists, the composition
root wires the deterministic implementation **only** in test/dev contexts, and any endpoint that
depends on an unimplemented port must fail loudly (e.g. not registered at all, or returning
`NOT_IMPLEMENTED`) rather than fabricating data.

---

## 5. Domain events and persistence

```text
command ─▶ use case ─┬─▶ domain aggregate mutation (emits domain event)
                     └─▶ IUnitOfWork: persist state + append events (same transaction)
```

Event envelope (persisted in `events`, see [`DATABASE.md`](DATABASE.md) §7):

| Field | Meaning |
| --- | --- |
| `eventId` | Stable UUID identity of the event; the deduplication key for consumers |
| `eventType` | Versioned, namespaced name (`order.accepted.v1`) |
| `schemaVersion` | Integer; bumped on any payload shape change |
| `aggregateType` / `aggregateId` | What the event is about |
| `aggregateVersion` | Per-aggregate monotonic counter; the optimistic concurrency guard |
| `sequence` | Global, gap-tolerant bigint for consumption ordering (not business ordering) |
| `occurredAt` | When the transition happened (business time, UTC) |
| `recordedAt` | When the row was written (persistence time, UTC) |
| `correlationId` | Ties together one user request / one orchestration run |
| `causationId` | The `eventId` (or command ID) that caused this event |
| `userId` | Actor/subject where applicable (nullable for system events) |
| `idempotencyKey` | Optional dedup key for externally triggered events |
| `payload` | `JSONB`, versioned by `schemaVersion`, serialised with decimal strings (never floats) |

Rules and limits:

- Events are written in the **same transaction** as the state change. No dual-write, no "emit after
  commit" best-effort.
- Event payloads carry decimal **strings** for monetary values; JSON numbers are read back as
  `Decimal`. Serialising money as a JSON float is a defect.
- `aggregateVersion` provides optimistic concurrency: two conflicting writers cannot both succeed.
- Consumers must be idempotent (dedup on `eventId`/idempotency key) and must tolerate at-least-once
  delivery.
- **Append-only is not the same as replayable.** Replay determinism additionally requires complete
  payloads, well-defined aggregate ordering, pure handlers, and recorded external inputs (market
  data, clock, config version). Those are design obligations, not properties of the table. See
  [`DECISIONS.md`](DECISIONS.md) ADR-0017.
- Cross-aggregate consistency is achieved within one transaction where possible; anything requiring
  asynchronous orchestration must be designed explicitly (and is not part of this scaffold).

---

## 6. Ledger accounting

The ledger is the accounting **source of truth**. Nothing may write a balance directly.

### Model

- `ledger_accounts`: per-user (and per-system) accounts typed by purpose, currency and asset.
- `ledger_entries`: append-only postings. Each row belongs to a `ledger_transaction_id` and an
  account, with a signed `amount NUMERIC` and an `entry_type`.
- **Double-entry invariant:** the sum of `amount` across all entries of one
  `ledger_transaction_id` is `0`. System/contra accounts absorb the other side.
- System accounts: `SYSTEM:VIRTUAL_MINT` (issues simulated funds), `SYSTEM:FEE_POOL`,
  `SYSTEM:INSURANCE_FUND` (liquidation shortfalls), `SYSTEM:FUNDING_CLEARING` (funding transfers).

### Representation of financial events

| Concept | Ledger representation |
| --- | --- |
| Initial virtual balance | `CREDIT` on the user's `COLLATERAL` account, `DEBIT` on `SYSTEM:VIRTUAL_MINT` |
| Reserved margin | Transfer `COLLATERAL → RESERVED_MARGIN` (both belong to the user; no economic change, reduces withdrawable/available) |
| Released margin | Reverse transfer `RESERVED_MARGIN → COLLATERAL` |
| Realized PnL (gain/loss) | `COLLATERAL` ↔ `SYSTEM:VIRTUAL_MINT` posting posted **at close/realization**, with `ref_type='trade'`, `ref_id=<trade id>` |
| Fees | `COLLATERAL → SYSTEM:FEE_POOL` at fill time (maker/taker separated by `entry_type`) |
| Funding payments | `COLLATERAL` ↔ `COLLATERAL` of counterparty via `SYSTEM:FUNDING_CLEARING`, one transaction per funding round per position |
| Liquidation adjustments | Penalty/fee `COLLATERAL → SYSTEM:FEE_POOL`; shortfall `SYSTEM:INSURANCE_FUND → SYSTEM:VIRTUAL_MINT`; residual positive equity returned to `COLLATERAL` |
| Unrealized PnL | **Never** a ledger entry. It is computed from mark price and position, and reported separately |

### Balances and equity

Balances are rebuildable projections (`ledger_balances`) over entries, never mutable columns:

```text
collateral_balance   = Σ entries on COLLATERAL
reserved_margin      = Σ entries on RESERVED_MARGIN
realized_pnl_total   = Σ entries of type REALIZED_PNL
unrealized_pnl       = Σ over open positions of mark-to-market value   (not in the ledger)
equity               = collateral_balance + reserved_margin + unrealized_pnl
free_margin          = equity - reserved_margin - Σ maintenance/initial requirements as defined
```

- Collateral and unrealized PnL must never be double counted: **unrealized PnL is excluded from the
  ledger** and added exactly once, in the equity computation, from position state.
- Realized PnL moves into `COLLATERAL` at realization and must not still appear in unrealized PnL for
  the same quantity.
- Corrections are **compensating entries** in a new transaction with a reason. Posted entries are
  immutable; `UPDATE`/`DELETE` on `ledger_entries` is blocked by permissions and a trigger.
- Rebuild: truncate the projection and replay all entries ordered by `(posted_at, entry_id)`, or per
  account by `(entry_id)`. A rebuild must reproduce balances exactly; a mismatch is a P0 defect.
- Rounding and quantisation policy is **PROPOSED — DECISION REQUIRED** (ADR-0007, ADR-0013). Until it
  is decided, no fee/PnL rounding code may be written.
- The API never trusts a client-computed balance; `GET /api/account/balance` output is derived
  server-side.

---

## 7. Entitlements and feature flags

```text
request ─▶ authenticate ─▶ authorize (role/ownership) ─▶ account status (blocked?) ─▶
          entitlement check(userId, featureKey) ─▶ risk checks ─▶ use case executes
```

- The four gates are independent: **authentication ≠ authorization ≠ account security status ≠
  subscription entitlement**. A free plan is not a security state; a blocked account is not a plan
  change.
- `IEntitlementService.check` returns a decision (`allowed`, `featureKey`, `source`, `reason`), never
  a bare boolean that hides reasoning. Application use cases call it; routes never do.
- Initial policy (ADR-0018): the free plan grants every currently implemented feature. Premium keys
  may be declared, but the free plan resolves them as allowed until a real plan matrix exists. This
  keeps the check in place from day one without blocking development.
- Feature flags are **database rows** with keys, safe defaults, descriptions, and audit metadata.
  Application code reads them through `IFeatureFlagRepository`; no hardcoded business decisions, no
  env-var toggles for product behaviour.
- Safe defaults: a missing or unreadable flag resolves to its declared default; premium-only
  behaviour defaults to **off** when unknown, non-monetary diagnostics may default on. Flag changes
  are audited (`admin_actions`) with actor, old value, new value, and reason.
- Domain and application never import a payment provider. Billing is out of scope (ADR-0023).

---

## 8. Market data abstraction

`IMarketDataProvider` is the only way market data enters the system.

Required semantics:

- `get_instruments()` → catalogue with tick size, step size, min notional, contract multiplier,
  max leverage, margin tiers (as configured, not hardcoded).
- `get_snapshot(instrument_ids)` → last price, mark price, timestamp, and staleness flag.
- Failures are explicit (`MarketDataUnavailable`, `MarketDataStale`, `InstrumentUnknown`); no silent
  fallback to a zero or last-known value without a staleness marker.
- Snapshots carry their own timestamp; PnL and liquidation always use the **mark price** (ADR-0011,
  PROPOSED) from a single consistent snapshot per calculation.
- Caching, rate limits, retries and backoff belong to the adapter, not to domain. Timeouts are
  mandatory for remote calls.
- Deterministic provider for tests and replay: serves recorded snapshots keyed by timestamp, so
  results are reproducible.

### Swapping providers without rewriting the domain

1. Implement the port in `infrastructure/market_data/<provider>.py`.
2. Satisfy the shared contract test suite for the port.
3. Map provider-specific vocabulary into domain value objects at the adapter boundary.
4. Select the adapter in the composition root (configuration-driven), not in use cases.
5. Record the change in `DECISIONS.md` (ADR-0020) and document any new failure modes in the API error
   codes.

Because `domain` and `application` mention only the port and domain value objects, no trading, PnL,
margin or liquidation code needs to change.

---

## 9. Simulation scenarios and historical replay

Simulated trading needs reproducibility:

- `IClock` supplies time. Domain and application never call `datetime.now()`; tests use a frozen
  clock, replay advances a recorded clock.
- Market data used by a simulation is recorded (snapshot + timestamp) so a scenario can be re-run.
- A scenario is a deterministic input sequence: clock ticks, price snapshots, and commands. Running
  the same scenario twice must produce identical ledger entries and events (same values, same order),
  which is the strongest practical test of domain and application purity.
- Replay limits, stated plainly: replay is **not** guaranteed for production history unless payloads
  are complete, external inputs were recorded, handlers are pure, and ordering is per aggregate.
  Cross-aggregate global order is not business order; consumers must dedupe and tolerate gaps.
- Scenario fixtures will live under `backend/tests/` once trading exists. No scenario runner is
  implemented in this scaffold.

---

## 10. Testing strategy

| Level | What it proves | Notes |
| --- | --- | --- |
| Architecture | Layer boundaries hold | `tools/check_architecture.py` + fixture tests |
| Domain unit | Invariants, decimal precision, rounding, policies | Pure, no I/O, frozen clock, property-based where useful |
| Application | Use cases orchestrate ports correctly; entitlement and authorization gates invoked | Fake ports, explicit assertions on outcomes and events |
| Port contract | Every implementation behaves identically | One suite, run against fake and real adapters |
| API | Request/response validation, status codes, error envelope, pagination, idempotency | FastAPI test client against real (containerised or migrated) database |
| Security | Admin authorization, ownership checks, block enforcement, generic auth errors | Explicit negative tests are mandatory, not optional |
| Ledger integrity | Zero-sum transactions, immutability, rebuild equality, no direct balance writes | Database-level tests including trigger enforcement |
| Events | Same-transaction append, version monotonicity, idempotent consumers, replay determinism | Include duplicate-delivery tests |
| Concurrency | Optimistic version conflicts, idempotency-key races | Two-writer simulations |
| Frontend | Components, API client behaviour, loading/empty/error states, a11y | Deterministic fixtures, clearly labelled as test data |

Rules: no test that asserts nothing; no test whose only purpose is a green badge; no mocking of the
thing under test; a failing test is fixed at the cause, not skipped. Backend tests run against
PostgreSQL (not SQLite) once persistence exists, because the schema relies on `NUMERIC`, `JSONB`,
`TIMESTAMPTZ`, partial indexes and triggers.

---

## 11. What this scaffold deliberately does not decide

Position mode (one-way vs hedge), margin mode (isolated vs cross), contract sizing, mark-price
source, margin requirements, fee model, funding simulation, liquidation/bankruptcy handling, real
market-data provider, real-time transport, admin provisioning, and billing are all **open**. See
[`DECISIONS.md`](DECISIONS.md). Code must not hardcode an answer to any of them.
