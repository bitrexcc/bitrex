# Architecture

Status: **PROPOSED** — this document describes the intended architecture for Bitrex. Nothing described
here is implemented yet. Decisions that are not yet made are marked `DECISION REQUIRED` and tracked in
[`DECISIONS.md`](DECISIONS.md).

---

## 1. Purpose and scope

Bitrex is a **crypto futures paper trading simulator**: a multi-user web application in which users
register, receive a virtual balance, and trade simulated perpetual-style futures contracts against
simulated market data. There is no real money, no exchange account, no custody, and no withdrawal.

This document defines:

- the components and their responsibilities,
- the layering rules and allowed dependency directions,
- the ports-and-adapters policy,
- how domain events are produced and persisted,
- how the virtual ledger works,
- how market data is abstracted so it can be replaced,
- how simulation and replay are intended to work,
- the testing strategy.

---

## 2. System context

```text
┌──────────────┐        HTTPS/JSON        ┌─────────────────────────────────────┐
│   Browser    │ ───────────────────────▶ │  frontend/  (Next.js App Router)    │
│  (user or    │ ◀─────────────────────── │  presentation only, no money math   │
│   admin)     │                          └─────────────────────────────────────┘
└──────────────┘                                        │  /api/* (REST/JSON)
                                                        ▼
                          ┌─────────────────────────────────────────────────────┐
                          │  backend/  (FastAPI)                                │
                          │                                                     │
                          │  Presentation ──▶ Application ──▶ Domain            │
                          │        │               ▲                            │
                          │        └──▶ Infrastructure ─┘                       │
                          └───────┬───────────────────────┬─────────────────────┘
                                  │                       │
                        ┌─────────▼─────────┐   ┌─────────▼──────────────┐
                        │  PostgreSQL       │   │  Market data provider  │
                        │  ledger, events,  │   │  (simulated now, real  │
                        │  orders, users    │   │   feed later — a port) │
                        └───────────────────┘   └────────────────────────┘
```

### Component responsibilities

| Component | Responsibility | Explicitly not responsible for |
| --- | --- | --- |
| `frontend/` | Rendering, navigation, form input, calling documented APIs, display formatting | Any financial calculation, authorization decision, or data persistence |
| `backend/presentation` | HTTP surface, validation of transport shape, auth dependencies, error mapping, DI wiring | Business rules, calculations, persistence |
| `backend/application` | Use-case orchestration, transaction boundaries, entitlement checks, port calls | Framework types, SQL, HTTP concerns |
| `backend/domain` | Entities, value objects, invariants, policies, domain events, pure services | I/O of any kind |
| `backend/infrastructure` | Concrete adapters: PostgreSQL, market data, auth, entitlements, event store, clock | Business decisions |
| PostgreSQL | Durable state: users, ledger, orders, positions, events, flags | Business logic (no stored procedures implementing trading rules) |
| Market data provider | Prices, instrument metadata, funding rates | Order matching, account state |

---

## 3. Four-layer architecture

```text
┌──────────────────────────────────────────────────────────────┐
│ Presentation                                                 │
│   FastAPI app, routers, request/response schemas,            │
│   auth dependencies, error→HTTP mapping, composition root     │
└───────────────────────────┬──────────────────────────────────┘
                            │ calls use cases
┌───────────────────────────▼──────────────────────────────────┐
│ Application                                                  │
│   Use cases, commands/queries, ports (interfaces),           │
│   DTOs, transaction & orchestration boundaries               │
└───────────────────────────┬──────────────────────────────────┘
                            │ uses domain model
┌───────────────────────────▼──────────────────────────────────┐
│ Domain                                                       │
│   Entities, value objects, invariants, policies,             │
│   domain events, pure domain services, domain exceptions     │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│ Infrastructure  (implements ports declared by inner layers)   │
│   SQLAlchemy repositories, event store, market data adapter,  │
│   password hashing, token issuing, entitlement adapter, clock │
└──────────────────────────────────────────────────────────────┘
```

### 3.1 Layer responsibilities

**Domain** (`backend/src/bitrex/domain/`)

- Entities: `Order`, `Position`, `LedgerEntry`, `Instrument`, `User`.
- Value objects: `Money`, `Price`, `Quantity`, `Leverage`, `MarginRequirement`, `OrderId`.
- Invariants and policies: minimum notional, price tick alignment, quantity step alignment, margin
  sufficiency, liquidation threshold.
- Domain events: `OrderPlaced`, `OrderFilled`, `PositionOpened`, `MarginReserved`, …
- Domain exceptions: `InsufficientMargin`, `InvalidQuantity`, `OrderNotCancellable`.
- Pure domain services: fee calculation, PnL calculation, liquidation price calculation — all
  `Decimal`, all side-effect free.

Must not import FastAPI, SQLAlchemy, Pydantic (transport models), asyncpg/psycopg, httpx, exchange SDKs,
or anything that performs I/O. `IClock` is injected; `datetime.now()` is not called in Domain.

**Application** (`backend/src/bitrex/application/`)

- Use cases, one class/function per business action: `PlaceOrder`, `CancelOrder`, `ClosePosition`,
  `GetAccountBalance`, `RegisterUser`.
- Commands and queries, with explicit input DTOs.
- **Ports** (interfaces) the use cases need: `IOrderRepository`, `ILedgerRepository`, `IEventStore`,
  `IMarketDataProvider`, `IEntitlementService`, `IUnitOfWork`, `IClock`, `IAuthProvider`.
- Transaction boundaries: a use case defines the unit of work. One HTTP request = one transaction
  unless explicitly documented otherwise.
- Entitlement checks: `IEntitlementService.check(user_id, feature_key)` is called here.
- Emits domain events by handing them to `IEventStore` inside the same transaction.

Must not import `infrastructure`, `presentation`, FastAPI, SQLAlchemy ORM models, or a DB driver.

**Infrastructure** (`backend/src/bitrex/infrastructure/`)

- SQLAlchemy mappings and repository implementations.
- Event store implementation with append-only enforcement.
- Market data adapters (simulated provider; later a real feed).
- Authentication adapters: password hashing, token issuance/validation, session storage.
- Entitlement adapter (initially: free plan grants all implemented features).
- Feature flag repository.
- System clock implementation.
- External integrations (deferred until needed).

Must not import `presentation`.

**Presentation** (`backend/src/bitrex/presentation/`)

- `app.py`: FastAPI application factory, middleware, exception handlers.
- `routers/`: one module per resource group (`auth`, `market`, `account`, `orders`, `positions`,
  `trades`, `plans`, `admin`).
- `schemas/`: Pydantic request/response models. These are **transport** models, not domain models.
- `dependencies/`: authentication, authorization, pagination, request-ID extraction.
- `errors.py`: mapping of domain/application exceptions to HTTP status + error code.
- `wiring/`: **the only place** allowed to import `infrastructure`; builds concrete adapters and
  injects them into use cases.

Handlers must not contain business logic: no calculations, no state machines, no direct repository use.

### 3.2 Dependency matrix

Rows import columns. `✔` = allowed, `✘` = forbidden, `△` = allowed only in the composition root.

| ↓ imports → | Domain | Application | Infrastructure | Presentation | stdlib | 3rd-party |
| --- | --- | --- | --- | --- | --- | --- |
| **Domain** | ✔ | ✘ | ✘ | ✘ | ✔ | ✘ |
| **Application** | ✔ | ✔ | ✘ | ✘ | ✔ | ✘¹ |
| **Infrastructure** | ✔ | ✔ | ✔ | ✘ | ✔ | ✔ |
| **Presentation** | ✔² | ✔ | △³ | ✔ | ✔ | ✔ |

1. Application may use only typing/utility libraries that carry no I/O and no framework semantics
   (e.g. `typing_extensions`). It must not import FastAPI, SQLAlchemy, Pydantic, or HTTP clients.
   If a DTO needs validation, validation belongs to Presentation schemas or Domain value objects.
2. Presentation may read Domain types (exceptions, value objects) to map errors and serialize output.
   It must not mutate aggregates or invoke domain policies directly.
3. Only inside `bitrex/presentation/wiring/`.

### 3.3 Enforcement

`backend/scripts/check_architecture.py` parses every module under `backend/src/bitrex` with `ast`,
derives the layer from the file path, and validates each import against the matrix above. It also
forbids framework imports inside `domain` and `application`, and forbids `presentation → infrastructure`
outside `presentation/wiring/`.

This is a real check, not a placeholder: it fails on actual violations as soon as code exists. It is
run in CI (`.github/workflows/ci.yml`) and must pass before backend work is considered done.

As the codebase grows, the same checker can be extended to:

- forbid `float` in money-handling modules (AST scan for `float(` and float literals in
  `domain/pricing`, `domain/ledger`, `application/use_cases/*`),
- forbid `datetime.now()` / `utcnow()` outside `infrastructure/clock.py`,
- forbid direct `asyncpg`/`psycopg` usage outside `infrastructure/persistence`.

Those extensions are documented here so they are added deliberately rather than improvised.

---

## 4. Ports and adapters policy

**Every external dependency is reached through a port.** A port is an abstract interface
(`typing.Protocol` or `abc.ABC`) declared by the layer that needs it — usually Application — and
implemented in Infrastructure.

### 4.1 Requirements for every port

1. **Explicit interface and contract.** The port is documented with: purpose, method signatures,
   input/output types, error semantics, and whether it is transactional.
2. **At least two implementations.** One deterministic/mock implementation for tests, and one real
   implementation. A port with a single implementation is untested abstraction.
3. **Contract tests.** Where practical, one test suite parameterized over both implementations, so the
   fake cannot drift from the real one. The fake must satisfy the same contract, not a convenient one.
4. **Explicit failure behavior.** Error, timeout, retry, and idempotency semantics are documented per
   method. "It raises something" is not a contract.

### 4.2 Port catalogue

| Port | Layer | Purpose | Real implementation | Test implementation | Status |
| --- | --- | --- | --- | --- | --- |
| `IMarketDataProvider` | Application | Current prices, mark price, instrument metadata, funding rates | Simulated provider; later a real feed | Deterministic scripted price provider | Not implemented |
| `IUserRepository` | Application | Load/persist users | PostgreSQL | In-memory | Not implemented |
| `IOrderRepository` | Application | Load/persist orders | PostgreSQL | In-memory | Not implemented |
| `IPositionRepository` | Application | Load/persist positions | PostgreSQL | In-memory | Not implemented |
| `ILedgerRepository` | Application | Append ledger entries, read derived balances | PostgreSQL | In-memory | Not implemented |
| `IEventStore` | Application | Append events, read by aggregate/correlation | PostgreSQL | In-memory | Not implemented |
| `IAuthProvider` | Application | Password hashing/verification, token issue/validate/revoke | Argon2id + JWT/opaque refresh | Stub issuing predictable test tokens | Not implemented |
| `IEntitlementService` | Application | `check(user_id, feature_key) -> Decision` | DB-backed plans/subscriptions | Always-allow / scripted denials | Not implemented |
| `IFeatureFlagRepository` | Application | Read flags with safe defaults | PostgreSQL | In-memory map | Not implemented |
| `IClock` | Application/Domain | Current UTC time | System clock | Frozen/manual clock | Not implemented |
| `IUnitOfWork` | Application | Transaction boundary, commit/rollback | SQLAlchemy session | No-op / nested | Not implemented |
| `IOrderMatchingEngine` | Application | Simulated execution of orders against market data | Simulation engine | Deterministic fill script | Not implemented |

### 4.3 What must not happen

- **No placeholder production adapters that pretend to work.** A class named `PostgresOrderRepository`
  that returns an empty list is worse than no class: it makes the system look integrated when it is
  not. If an adapter is not implemented, the module does not exist, and the port has only its test
  double.
- **No port that leaks its implementation.** No `asyncpg.Connection` in a port signature, no ORM model
  in a port return type, no framework exception in a port's error contract.
- **No business logic in an adapter.** An adapter translates; it does not decide.

Expected real implementations are recorded in `DECISIONS.md` (ADR-014 for market data, ADR-017 for
authentication) so the intent survives staffing changes.

---

## 5. Domain events and event persistence

### 5.1 Why events

The event log is the audit trail and the debugging substrate. It answers "what happened, in what order,
and why" for every account — which is the difference between a simulator you can reason about and one
you cannot.

### 5.2 Event envelope

Every event carries:

| Field | Meaning |
| --- | --- |
| `event_id` | Producer-generated stable identifier (UUIDv7 recommended — time-ordered, unique) |
| `event_type` | Namespaced string, e.g. `order.filled`, `position.opened`, `ledger.entry_appended` |
| `event_version` | Integer payload schema version, starts at `1` |
| `aggregate_type` | `order`, `position`, `account`, `user`, `instrument`, `feature_flag` |
| `aggregate_id` | Identity of the aggregate the event belongs to |
| `user_id` | Owning user, nullable for system events |
| `occurred_at` | Business time, from `IClock` |
| `recorded_at` | Persistence time, DB `now()` |
| `correlation_id` | One end-to-end request or system operation |
| `causation_id` | `event_id` of the immediate cause, nullable |
| `deduplication_key` | Optional unique key for producer retries |
| `payload` | `JSONB`, validated against the versioned schema |

### 5.3 Append-only enforcement

- No `UPDATE` or `DELETE` on `events`. Enforced by database permissions and a trigger
  (`docs/DATABASE.md` §7.4), not only by convention.
- `event_id` is a primary key, so a retried append fails rather than duplicating.
- Application code never mutates a persisted event; corrections are new events that reference the
  original (`causation_id`).

### 5.4 Ordering

- Events are appended in one transaction per use case, so **insertion order within a transaction is
  meaningful** and reflects the order in which the aggregate changed.
- A database sequence provides a total insertion order, but it is **not** a causal order across
  concurrent transactions. Two orders submitted concurrently have no meaningful relative order.
- `occurred_at` can go backwards relative to `recorded_at` (clock skew, retries, backfills). UI and
  admin views must label which ordering they display.
- Per-aggregate ordering is the only ordering the domain relies on, enforced by loading the aggregate
  and appending in the same unit of work.

### 5.5 Replay

Replay means: reconstruct aggregate or account state by folding an ordered stream of events through
the same domain logic that produced them.

**What the append-only log gives us:** the complete input history and an audit trail.

**What it does not give us automatically:** deterministic replay. Determinism additionally requires:

1. **Deterministic external inputs.** Market prices at fill time must be recorded with the event (or
   be replayable from a recorded feed), not re-fetched. Live data makes replay non-deterministic.
2. **Versioned business rules.** A fee formula change alters the fold result. Replay must know which
   rule version applied, which is why `event_version` and a rules version are recorded.
3. **A defined fold order.** Global insertion order is not sufficient under concurrency; replay must
   order per aggregate and respect causality.
4. **Idempotent application.** Re-applying an event must not double-count. Consumers track applied
   `event_id`s.
5. **A snapshot + tail strategy** for performance: periodic snapshots plus replay of the tail, with
   the snapshot's event offset recorded.

Bitrex therefore treats replay as a **designed capability with stated limits**, and documents those
limits rather than asserting a guarantee. See `DECISIONS.md` ADR-013.

### 5.6 Event catalogue (initial, proposed)

`user.registered`, `user.blocked`, `user.unblocked`, `session.created`, `session.revoked`,
`ledger.account_opened`, `ledger.entry_appended`, `order.placed`, `order.accepted`, `order.rejected`,
`order.partially_filled`, `order.filled`, `order.cancelled`, `order.expired`,
`position.opened`, `position.increased`, `position.reduced`, `position.closed`,
`position.liquidated`, `funds.reserved`, `funds.released`, `fee.charged`, `funding.applied`,
`feature_flag.changed`, `admin.action_recorded`.

Each event type's payload schema is documented alongside its implementation and versioned.

---

## 6. Ledger accounting

### 6.1 Principle

**The ledger is the single source of truth for money.** Balances are a derived projection, never a
mutable column.

```text
ledger_entries (append-only)  ──fold──▶  balance (derived / cached projection)
```

- Double-entry: every transaction posts balanced debits and credits across accounts.
- An entry is never updated or deleted. A mistake is fixed by appending a compensating entry that
  references the original.
- A cached balance (e.g. `ledger_accounts.cached_balance`) is allowed **only** as an optimization and
  must be rebuildable from entries at any time. A rebuild script is part of the design, not an
  afterthought.

### 6.2 Account model

Per user, at minimum:

| Account kind | Purpose | Normal balance |
| --- | --- | --- |
| `WALLET` | Total virtual equity held for the user | credit |
| `AVAILABLE` | Spendable / withdrawable-to-trade funds | credit |
| `RESERVED_MARGIN` | Margin locked by open positions and resting orders | credit |
| `FEES` | Accumulated fees (system account or per-user counter-account) | debit/credit |
| `REALIZED_PNL` | Accumulated realized trading result | debit/credit |
| `FUNDING` | Accumulated funding payments | debit/credit |
| `LIQUIDATION` | Liquidation-related adjustments, insurance-style sink | debit/credit |

Exact account taxonomy is `PROPOSED` (ADR-015). The invariant that must hold regardless:

```text
sum(debits) == sum(credits)   per transaction
available + reserved_margin == wallet - fees - realized_pnl_delta - funding - liquidation_adjustments
```

(the second identity is illustrative and must be restated precisely when the account model is fixed).

### 6.3 Representing the required movements

| Business fact | Ledger representation |
| --- | --- |
| Initial virtual balance | One opening transaction: credit `WALLET`, debit a system `FAUCET`/`EQUITY_SOURCE` counter-account. Recorded once per user, idempotent by user id. |
| Reserved margin (open position / resting order) | Move from `AVAILABLE` to `RESERVED_MARGIN`. Total equity unchanged. |
| Released margin (close / cancel) | Move from `RESERVED_MARGIN` back to `AVAILABLE`. |
| Realized PnL (profit) | Credit `AVAILABLE`, debit `REALIZED_PNL`. |
| Realized PnL (loss) | Debit `AVAILABLE`, credit `REALIZED_PNL`. |
| Fees | Debit `AVAILABLE`, credit `FEES`. Charged at execution; policy in ADR-009. |
| Funding payment | Debit/credit `AVAILABLE` against `FUNDING`, at funding timestamps. Policy in ADR-010. |
| Liquidation adjustment | Debit `AVAILABLE`/`RESERVED_MARGIN`, credit `LIQUIDATION`; any residual handled per ADR-012. |

### 6.4 Unrealized PnL and collateral — the double-counting trap

Unrealized PnL is **not** a ledger entry and **not** part of the ledger balance. It is a derived,
point-in-time figure:

```text
equity            = ledger_balance(available + reserved_margin)
unrealized_pnl    = Σ over open positions of position_pnl(mark_price)
margin_balance    = equity + unrealized_pnl        # "equity with unrealized", used for margin ratio
```

Rules:

- Never post unrealized PnL to the ledger on every tick. It is only realized on close (or on
  liquidation settlement), and *then* it becomes a ledger entry.
- Never add unrealized PnL to `available` for the purposes of "how much can I open". Opening capacity
  derives from `available` (which already excludes reserved margin) — not from equity-with-unrealized.
- Never report "balance" to the user without stating which of `wallet`, `available`,
  `equity_with_unrealized` you mean. Ambiguity here is how simulators end up with two different
  numbers for the same account. The API contract names each field explicitly
  (`docs/API.md` §7.2).

### 6.5 Concurrency

- Ledger appends for one account are serialized by a row lock on `ledger_accounts` (or an advisory
  lock keyed by account) inside the transaction.
- The derived balance is recomputed from entries within the locked transaction, or updated in the same
  transaction as the append. A balance read outside the lock is a cache, not a fact.
- Idempotency: a unique constraint on `(account_id, idempotency_key)` prevents a retried request from
  double-posting.

---

## 7. Simulation and replay

### 7.1 Simulation scenarios

A **scenario** is a deterministic, replayable market environment: a recorded or scripted sequence of
prices (and funding events) with timestamps, used to drive the simulated matching engine.

- Scenarios are data, not code: stored as recorded price series, addressed by id.
- A scenario run records its scenario id and the price points it consumed, so an outcome can be
  reproduced later.
- `DECISION REQUIRED`: whether scenarios are seeded synthetic walks, recorded historical data, or both
  (ADR-014).

### 7.2 Historical replay

Two distinct meanings — do not conflate them:

| Term | Meaning | Purpose |
| --- | --- | --- |
| **Market replay** | Re-feeding recorded prices into the simulator at simulated time | Reproduce or backtest trading behavior |
| **Event replay** | Folding the event log to rebuild state | Audit, rebuild projections, debug |

Market replay drives new simulated activity. Event replay reconstructs what already happened. Market
replay must **not** write new events into a production event stream without a clearly separated
namespace (e.g. `simulation_run_id` on the run, not on the ledger).

### 7.3 Determinism requirements

For a simulation run to be reproducible: fixed seed, recorded price series, frozen clock, deterministic
fee/funding rules with a recorded rules version, and a deterministic order of processing within each
simulated timestamp. Anything time- or randomness-dependent must come from `IClock` or a seeded
generator passed through a port.

---

## 8. Market data abstraction

### 8.1 The port

```python
class IMarketDataProvider(Protocol):
    async def get_price(self, symbol: str) -> PriceQuote: ...
    async def get_prices(self, symbols: Sequence[str]) -> Mapping[str, PriceQuote]: ...
    async def get_instruments(self) -> Sequence[InstrumentSpec]: ...
    async def get_funding_rate(self, symbol: str) -> FundingRate | None: ...
    async def health(self) -> ProviderHealth: ...
```

`PriceQuote` carries `symbol`, `last`, `mark`, `bid`, `ask`, `source_timestamp`, `received_at`. Note
that `last` and `mark` are **separate fields**: which one drives PnL and liquidation is a business
decision (ADR-006), not a provider detail.

Contract requirements:

- **Errors:** a typed `MarketDataUnavailable` / `MarketDataTimeout` error. Never return a stale price
  silently as if it were current.
- **Staleness:** every quote carries `source_timestamp`; consumers decide a staleness threshold and
  must refuse to price risk off a stale quote.
- **Timeouts and retries:** bounded, documented, with jitter; retries never re-price an already
  executed fill.
- **Idempotency:** reads are idempotent by nature; any write path (none today) must be explicitly keyed.

### 8.2 Changing the provider without rewriting the domain

The domain knows nothing about where prices come from. It receives `Price`/`MarkPrice` values and an
`InstrumentSpec`. Therefore:

1. Add a new adapter implementing `IMarketDataProvider` in `infrastructure/marketdata/`.
2. Satisfy the shared contract test suite (the same suite the simulated provider passes).
3. Wire the new adapter in `presentation/wiring/` — a one-line composition change.
4. No Domain or Application file changes. If a change is required there, the abstraction leaked, and
   that is the bug to fix.

Mapping between provider symbols and Bitrex instruments is an adapter concern (`InstrumentSpec`
mapping table), not a domain concern.

### 8.3 Real-time transport

Polling vs SSE vs WebSockets is **`DECISION REQUIRED`** (ADR-015). Until decided, the API exposes
only request/response endpoints (`docs/API.md` §5). No streaming endpoint is documented or implemented.

---

## 9. Entitlements and feature flags

```text
Use case ──▶ IEntitlementService.check(user_id, feature_key) ──▶ Decision(allowed, reason, source)
                 ▲
                 └── adapter reads plans / subscriptions / plan_features (and flags)
```

Rules:

1. The **interface exists before any premium feature does.** Call sites are added with the feature, not
   retrofitted after.
2. **Initial policy:** the free plan grants every currently implemented feature. The adapter returns
   `allowed=True` for all known keys — but it returns a *decision object*, so policy can change without
   changing callers.
3. **Independence from security.** `check()` answers "does this plan include this feature?", never "may
   this user act?". Account status (active/blocked) and roles are evaluated separately and take
   precedence. A blocked user with a paid plan is blocked.
4. **Flags ≠ entitlements.** A flag is an operational switch (environment, rollout, kill switch). An
   entitlement is a commercial right. A feature is available only if **both** the flag is on and the
   entitlement allows it — and neither implies the other.
5. **Flags are DB-backed** with `default_value`, `description`, `updated_by`, `updated_at`, and an
   audit record per change. Unknown flag ⇒ documented default; for money-moving paths the default is
   off.
6. **No billing coupling.** Domain and Application never import a payment SDK. Billing, when it exists,
   is an Infrastructure adapter that updates `subscriptions` — and it is out of scope now.

---

## 10. Testing strategy

Tests are layered to match the architecture. Fast, deterministic tests at the bottom; few, slow tests
at the top.

| Level | Scope | Tooling | What it must prove |
| --- | --- | --- | --- |
| Domain unit | Value objects, invariants, policies, PnL/fee/liquidation math | pytest, pure functions, no I/O | `Decimal` correctness, rounding, boundary conditions, overflow/precision limits |
| Application use case | Use cases with fake ports | pytest + in-memory fakes | Orchestration, entitlement checks, transaction boundaries, emitted events |
| Port contract | Each port's real and fake implementations | pytest parameterized over both | The fake obeys the same contract as the real adapter |
| Persistence integration | Repositories, ledger, event store | pytest + real PostgreSQL (test database) | Constraints, immutability triggers, concurrency, idempotency |
| API | Routes, validation, error mapping, auth | FastAPI `TestClient` | Status codes, error shape, 401/403 on admin routes, decimal-as-string serialization |
| Architecture | Import boundaries | `check_architecture.py` | No layer violations |
| Frontend unit | Components, hooks, API client | Vitest + Testing Library | Loading/empty/error states, formatting, no business math |
| Frontend contract | Types vs documented API | generated types + type check | Client cannot call an undocumented endpoint |
| E2E (later) | Critical flows | Playwright | Register → trade → close, admin block flow |

Mandatory test cases before financial features ship (none exist yet):

- Ledger: entries are immutable; balances equal the fold of entries; compensating entries restore a
  corrected balance; concurrent appends cannot produce a lost update.
- Decimal precision: no float appears in a money path; rounding is explicit and matches policy.
- Events: appends are idempotent by key; replay of a stream is stable; a duplicate `event_id` is
  rejected.
- Authorization: every `/api/admin/*` route returns 403 without the admin role and 401 without a token.
- Liquidation and risk boundaries: exact-threshold behavior (at maintenance margin, just above, just
  below).

Anti-patterns, explicitly forbidden: tests that assert a mock was called but not what it did; tests
that pass because they assert nothing; skipping a test to make CI green; snapshot tests over financial
values without asserting the values.

---

## 11. Cross-cutting concerns

| Concern | Approach |
| --- | --- |
| IDs | UUIDv7 for entities and events (time-ordered, index-friendly) — proposed in ADR-013. |
| Time | UTC everywhere. `TIMESTAMPTZ` in DB. `IClock` in code. Never naive datetimes. |
| Money in transport | Decimal strings in JSON (`"1234.56"`), never JSON numbers. |
| Errors | One error envelope, stable machine-readable codes (`docs/API.md` §3). |
| Logging | Structured JSON, `correlation_id` on every line, secrets redacted. |
| Config | Environment variables, validated at startup, documented in `.env.example`. |
| Migrations | Alembic, forward-only, reviewed; no autogenerate-into-prod. |
| Observability | Structured logs now; metrics/tracing deferred (`DECISION REQUIRED`, ADR-020). |

---

## 12. What this document does not authorize

Nothing here is implemented. In particular this repository contains **no**:

- authentication or session handling,
- order matching or execution,
- position, margin, funding, or liquidation logic,
- ledger implementation or migrations,
- market data integration,
- billing or subscription enforcement.

Building any of the above requires the corresponding `DECISION REQUIRED` items in
[`DECISIONS.md`](DECISIONS.md) to be resolved first.
