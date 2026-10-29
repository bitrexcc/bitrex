# Architecture Decision Register

This register records decisions that shape Bitrex, plus decisions that are **still open**.

**Rules for this file**

- It is a shared document. Neither agent may edit it unilaterally — see `AGENTS.md` §8.
- Status values:
  - **ACCEPTED** — decided. Code may rely on it.
  - **PROPOSED** — a default chosen to unblock scaffolding. Not yet approved. Code may be written
    against it only if it is reversible and documented as provisional.
  - **DECISION REQUIRED** — a real business/product choice. **Do not implement around it.** Do not
    invent an answer. Ask the owner named in the entry.
  - **SUPERSEDED** — replaced by a later ADR (link it).
- A "default selected for scaffolding" is never the same thing as an approved business rule. Where this
  document says a default was chosen to make the scaffold coherent, that is stated explicitly.
- Nothing here records user approval that did not happen.

**Owners** — `PO` = product owner (human, decides business rules), `A` = Person A / backend,
`B` = Person B / frontend, `AB` = both.

| ADR | Title | Status | Owner |
| --- | --- | --- | --- |
| [001](#adr-001) | Backend stack | ACCEPTED | A |
| [002](#adr-002) | Frontend stack | ACCEPTED | B |
| [003](#adr-003) | Repository layout and two-agent ownership | ACCEPTED | AB |
| [004](#adr-004) | API style: REST/JSON, contract-first, OpenAPI | ACCEPTED | AB |
| [005](#adr-005) | PostgreSQL and migration strategy | ACCEPTED | A |
| [006](#adr-006) | Price source for PnL and liquidation: mark vs last | DECISION REQUIRED | PO |
| [007](#adr-007) | Position mode: one-way vs hedge | DECISION REQUIRED | PO |
| [008](#adr-008) | Decimal precision and rounding policy | PROPOSED | PO + A |
| [009](#adr-009) | Fee model | DECISION REQUIRED | PO |
| [010](#adr-010) | Funding-rate simulation | DECISION REQUIRED | PO |
| [011](#adr-011) | Initial and maintenance margin policy | DECISION REQUIRED | PO |
| [012](#adr-012) | Liquidation execution and bankruptcy handling | DECISION REQUIRED | PO |
| [013](#adr-013) | Event identity, ordering, and replay guarantees | PROPOSED | A |
| [014](#adr-014) | Market data provider and simulation data source | DECISION REQUIRED | PO + A |
| [015](#adr-015) | Real-time transport: polling, SSE, or WebSocket | DECISION REQUIRED | AB |
| [016](#adr-016) | Idempotency strategy | PROPOSED | A |
| [017](#adr-017) | Authentication and session strategy | DECISION REQUIRED | PO + A |
| [018](#adr-018) | Subscription and entitlement behavior | ACCEPTED | PO |
| [019](#adr-019) | Feature flag storage and evaluation | ACCEPTED | A |
| [020](#adr-020) | Observability and error tracking | DECISION REQUIRED | A |
| [021](#adr-021) | License | DECISION REQUIRED | PO |
| [022](#adr-022) | Admin role provisioning | DECISION REQUIRED | PO + A |
| [023](#adr-023) | Contract sizing and quantity units | DECISION REQUIRED | PO |
| [024](#adr-024) | Margin mode: isolated vs cross | DECISION REQUIRED | PO |
| [025](#adr-025) | Frontend data fetching and state management | PROPOSED | B |

Summary: **5 accepted**, **5 proposed**, **15 requiring a decision**. The application cannot be
implemented correctly until the `DECISION REQUIRED` items that gate it — ADR-006, 007, 009, 010, 011,
012, 017, 023, 024 — are resolved.

---

## ADR-001
### Backend stack — **ACCEPTED**

**Context.** No stack existed in the repository. A Python backend was chosen because the team's
familiarity and the ecosystem's numeric/typed tooling fit a financial simulator.

**Decision.** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2 (typed, async), Alembic, PostgreSQL,
pytest, Ruff, mypy (strict on domain/application). Dependency management with `uv`.

**Alternatives considered.** Node/TypeScript (single language across the repo, but weaker `Decimal`
ergonomics and no mature typed ORM story matching the team's needs); Go (fast, but slower iteration for
a two-person team).

**Consequences.** Two languages in the repo. `Decimal` is native, which directly supports ADR-008.
Type checking must be configured, not assumed. This is a scaffolding default and is treated as accepted
for the purposes of this foundation.

---

## ADR-002
### Frontend stack — **ACCEPTED**

**Context.** No stack existed. The admin panel and trading UI need routing, server components for
authenticated pages, and strict typing against the API contract.

**Decision.** Next.js (App Router), React, TypeScript in `strict` mode, ESLint, Prettier. Node package
manager: npm (the default that ships with Node; no lockfile conflict exists yet).

**Consequences.** App Router conventions (server vs client components) must be documented for the
frontend agent. No UI library chosen yet — that is a presentation decision for Person B and does not
affect the contract.

---

## ADR-003
### Repository layout and two-agent ownership — **ACCEPTED**

**Context.** Two developers, each driving an AI agent, must work in parallel without colliding. Agents
left unconstrained will happily "fix" the other side's code.

**Decision.** A single repository with `backend/` (Person A) and `frontend/` (Person B), plus
root-level shared documentation and configuration. Hard directory ownership, enforced by explicit rules
in `AGENTS.md` §2 and a shared-change proposal protocol. `docs/API.md` is the coordination surface.

**Consequences.** Shared changes cost a round trip through a human. That is the intended trade: a
slower contract change is cheaper than two agents diverging. Cross-cutting refactors are more
expensive and must be batched deliberately.

---

## ADR-004
### API style: REST/JSON, contract-first, OpenAPI — **ACCEPTED**

**Context.** Two independent implementations need a stable interface, written before either exists.

**Decision.** REST over JSON, all endpoints under `/api/`, documented in `docs/API.md` as the
authoritative human-readable contract, with a generated OpenAPI schema as the machine-readable mirror
once routes exist. Status codes follow HTTP semantics. Money is serialized as decimal strings.

**Alternatives considered.** GraphQL (more flexible queries, but a second schema language and harder
contract review for a two-person team); tRPC (excellent DX, but couples both sides to TypeScript).

**Consequences.** The contract is prose-first; drift is possible until OpenAPI generation exists, which
is why `scripts/check_docs.py` verifies that documented paths are internally consistent and that
`docs/ADMIN.md` references only paths defined in `docs/API.md`.

---

## ADR-005
### PostgreSQL and migration strategy — **ACCEPTED**

**Context.** The domain needs exact numeric types, transactional integrity, `JSONB` for event payloads,
and strong constraint support.

**Decision.** PostgreSQL 16+. `NUMERIC` for all monetary and quantity values, `TIMESTAMPTZ` for all
timestamps, `JSONB` for event payloads. Alembic for migrations: forward-only, one migration per
logical change, reviewed, with a documented downgrade or an explicit "not reversible" note. No
autogenerate applied directly to a shared database.

**Consequences.** No SQLite in tests — integration tests use a real PostgreSQL instance because
constraint and trigger behavior (immutability, partial indexes) is part of what is being tested.

---

## ADR-006
### Price source for PnL and liquidation: mark price vs last traded price — **DECISION REQUIRED**

**Context.** Unrealized PnL, margin ratio, and liquidation price all depend on "the price". Using the
last traded price makes a position liquidatable on a single thin wick; using mark price (typically an
index-based composite) is what real venues do to resist manipulation.

**Options.**

1. **Mark price** for unrealized PnL, margin ratio, and liquidation; last price only for display and
   for triggering limit/market fills. Matches industry practice, less manipulable.
2. **Last traded price** for everything. Simpler, one number, but produces unfair liquidations on wicks
   and is trivially manipulable in a simulator with a thin book.
3. **Configurable per instrument** (mark for liquidation, last for PnL, etc.). Maximum flexibility,
   maximum chance of an inconsistent system.

**Recommendation (not a decision).** Option 1. The API and schema already carry both `last` and `mark`
so either option is implementable without a contract change.

**Blocked work until decided.** Liquidation engine, margin ratio computation, `/api/market/prices`
semantics for the `markPrice` field, and the `positions` table's `unrealized_pnl` semantics.

---

## ADR-007
### Position mode: one-way vs hedge — **DECISION REQUIRED**

**Context.** In one-way mode a user holds at most one net position per instrument (long or short,
size signed). In hedge mode a user may hold a long and a short simultaneously, each tracked separately,
with explicit position sides.

**Options.**

1. **One-way (net)** — one position row per `(user, instrument)`. Simpler accounting, simpler PnL,
   fewer edge cases on close. Reduces UI complexity.
2. **Hedge** — multiple position rows per `(user, instrument)`, distinguished by `position_side`. More
   realistic for some strategies, but every close/TP/SL/liquidation path must be side-aware.

**Recommendation (not a decision).** One-way for a first release; the schema keeps a `position_side`
column so hedge mode is not a migration-level rewrite.

**Consequences either way.** The schema in `docs/DATABASE.md` includes `position_side` and a partial
unique index shaped for one-way mode. Choosing hedge mode requires changing that index and every
close path. **Do not lock this in by implementing one side's assumptions silently.**

---

## ADR-008
### Decimal precision and rounding policy — **PROPOSED**

**Context.** Rounding is a business rule that moves money. Left implicit, it produces discrepancies
that are impossible to audit.

**Proposed default (scaffolding default, not approved policy).**

| Quantity | Type | Scale | Rounding |
| --- | --- | --- | --- |
| Prices | `NUMERIC(28, 8)` | 8 | `ROUND_HALF_UP` to instrument tick |
| Quantities / contract size | `NUMERIC(28, 8)` | 8 | `ROUND_DOWN` to instrument step (never round a size up) |
| Fees | `NUMERIC(28, 8)` | 8 | `ROUND_HALF_UP`, charged in quote currency |
| PnL | `NUMERIC(28, 8)` | 8 | `ROUND_HALF_UP` at realization only |
| Margin / balances | `NUMERIC(28, 8)` | 8 | `ROUND_HALF_UP` |
| Funding rate | `NUMERIC(18, 10)` | 10 | as provided by the rate source |

**Rules that apply regardless of the final numbers.** Quantities round **down** (never grant a user
more size than they asked for). Intermediate calculations keep full `Decimal` precision and round only
at defined boundaries (fill, ledger posting, API serialization). Serialization uses plain decimal
notation, never scientific notation.

**Consequences.** Per-instrument precision (tick/step) overrides these defaults and lives in
`instruments.price_scale` / `quantity_scale`. Requires PO sign-off before financial code is written.

---

## ADR-009
### Fee model — **DECISION REQUIRED**

**Context.** Fees affect PnL, ledger postings, and displayed numbers. The model must be fixed before
the ledger's fee postings are implemented.

**Options.** (a) flat percentage of notional per side (maker/taker split); (b) flat percentage of
notional, single rate; (c) fixed fee per contract; (d) tiered by 30-day volume.

**Open sub-questions.** Is the fee charged on open only, or open and close? On notional or on
margin? Are maker and taker different? Is there a minimum fee? Is there a fee cap?

**Recommendation (not a decision).** (a) with a documented maker/taker split, charged per fill on
notional, because it is the easiest to reason about and matches user expectations.

**Blocked work.** `fee.charged` event payload, `trades.fee` semantics, ledger fee postings.

---

## ADR-010
### Funding-rate simulation — **DECISION REQUIRED**

**Context.** Perpetual futures have no expiry; funding payments tether the contract to spot. A
simulator must either simulate funding or explicitly omit it.

**Options.** (a) Fixed interval (e.g. every 8h) with a rate derived from a simulated premium;
(b) static configured rate per instrument; (c) no funding at all in v1.

**Open sub-questions.** Interval and timestamps; whether funding applies to positions only or also to
resting orders; how the rate is computed from mark vs index; whether the simulator fast-forwards time.

**Recommendation (not a decision).** (b) for v1 — a configured per-instrument rate applied on a fixed
interval — because it is deterministic and testable, then move to (a).

**Blocked work.** `funding.applied` event, `FUNDING` ledger account postings, position PnL display.

---

## ADR-011
### Initial and maintenance margin policy — **DECISION REQUIRED**

**Context.** Leverage, initial margin, and maintenance margin determine how much a user can open and
when they get liquidated. These numbers define the entire risk character of the product.

**Options.** (a) Fixed leverage per instrument (e.g. 20x) with maintenance margin a fixed fraction of
initial; (b) leverage tiers by notional size, with maintenance margin rising per tier; (c) user-selectable
leverage within a per-instrument cap.

**Open sub-questions.** Leverage cap per instrument; whether the user picks leverage; tier boundaries;
whether maintenance margin is a percentage of notional or of initial margin; how margin is computed for
a partially filled order.

**Recommendation (not a decision).** (c) with a per-instrument cap, since users expect to choose
leverage — but this materially changes the UI and the risk engine, so it needs an explicit decision.

**Blocked work.** `MarginRequirement` value object, `positions.leverage` semantics, liquidation trigger.

---

## ADR-012
### Liquidation execution and bankruptcy handling — **DECISION REQUIRED**

**Context.** When margin falls below maintenance, the position must be closed. How it is closed, at
what price, and what happens to a deficit determine whether the ledger can go negative.

**Options.** (a) Market-close at mark price, absorb any deficit as a system loss; (b) market-close with
partial liquidation until margin is restored; (c) simulated order-book liquidation with slippage.

**Open sub-questions.** Is there an insurance fund? Can a user's balance go negative (and is it
clamped to zero)? Is there an auto-deleverage step? What event sequence is emitted? Is the liquidation
fee different from the trading fee?

**Recommendation (not a decision).** (a) with the balance clamped at zero and the residual posted to a
`LIQUIDATION` system account, because it keeps the ledger balanced and is auditable.

**Blocked work.** Liquidation engine, `position.liquidated` payload, `LIQUIDATION` account postings.

---

## ADR-013
### Event identity, ordering, and replay guarantees — **PROPOSED**

**Context.** The event log is the audit substrate. Its guarantees must be stated honestly, because
"we have an event log, therefore we can replay" is false.

**Proposed decisions.**

- `event_id`: UUIDv7 — time-ordered for index locality, globally unique, generated by the producer.
  (Alternative: ULID. Rejected for now: UUIDv7 has broader library support.)
- Ordering: a `BIGSERIAL` `sequence` gives total insertion order; **per-aggregate order is the only
  order the domain relies on.** `occurred_at` is not a sort key.
- Replay: snapshot + tail fold, per aggregate, using recorded inputs. Determinism requires recorded
  market data, versioned rules, and idempotent application — all three are prerequisites, not
  consequences of the log.
- The system does **not** claim bit-for-bit deterministic replay across rule versions.

**Consequences.** Consumers must be idempotent by `event_id`. Any consumer that assumes global
ordering is buggy and must be rejected in review.

---

## ADR-014
### Market data provider and simulation data source — **DECISION REQUIRED**

**Context.** The simulator needs prices. Options range from fully synthetic to a real exchange feed.
This choice determines whether "historical replay" is even possible and whether the product needs
network access at runtime.

**Options.** (a) Seeded synthetic random walk generated in-process; (b) recorded historical series
replayed from a fixture store; (c) live public feed from an exchange (e.g. public REST/WS market data);
(d) hybrid: recorded for replay, live for real-time.

**Open sub-questions.** Which venue/symbols; tick granularity; whether live data requires credentials;
licensing of recorded data; whether the simulator must work offline.

**Recommendation (not a decision).** (d) eventually, (b) for the first implementation, because
recorded data makes tests and replays deterministic.

**Note.** Regardless of choice, the domain is insulated by `IMarketDataProvider` (see
`ARCHITECTURE.md` §8.2). No domain code changes when the provider changes.

---

## ADR-015
### Real-time transport: polling, SSE, or WebSocket — **DECISION REQUIRED**

**Context.** Price updates and order status changes need to reach the UI. The choice affects the
frontend architecture, the backend's concurrency model, and the API contract.

**Options.** (a) Client polling of `GET /api/market/prices` at a fixed interval — simplest, no new
contract surface, higher latency and load; (b) Server-Sent Events — one-way push, works over plain
HTTP, simple server; (c) WebSocket — bidirectional, lowest latency, most operational complexity
(connection state, auth on upgrade, fan-out, backpressure).

**Recommendation (not a decision).** (a) for the first implementation; the contract is designed so a
later SSE/WS stream is additive, not breaking. **No streaming endpoint is documented today** — the
frontend must not assume one exists.

---

## ADR-016
### Idempotency strategy — **PROPOSED**

**Context.** Order submission and any money-moving POST can be retried by the client, a proxy, or a
user double-click. Without idempotency, retries create duplicate orders and duplicate ledger entries.

**Proposed decisions.**

- Clients send `Idempotency-Key` (UUIDv7) on every unsafe `POST` that creates or moves money.
- The backend stores `(user_id, idempotency_key, endpoint, request_hash, response_status, response_body)`
  with a documented TTL, and returns the stored response on replay.
- Same key + different request body ⇒ `409 IDEMPOTENCY_KEY_REUSED`.
- Missing key on an order-creating endpoint ⇒ `400 IDEMPOTENCY_KEY_REQUIRED`.
- The key is enforced at the database level by a unique constraint, not only in application code.

**Consequences.** The frontend must generate and retain a key across retries of the same logical
action (and must generate a *new* key for a genuinely new order). This is documented in
`docs/API.md` §2.9 and `frontend/AGENTS.md`.

---

## ADR-017
### Authentication and session strategy — **DECISION REQUIRED**

**Context.** The auth mechanism determines the token storage model, the logout semantics, the refresh
flow, and what the frontend must implement. It is security-critical and hard to change later.

**Options.** (a) Short-lived JWT access token + opaque rotating refresh token stored hashed in
`sessions`; (b) opaque session cookie only, server-side session store; (c) JWT access + JWT refresh.

**Open sub-questions.** Cookie (`HttpOnly`, `SameSite`) vs `Authorization: Bearer`; access token TTL;
refresh TTL and rotation policy; multi-device sessions; whether email verification is required; whether
registration grants a virtual balance immediately.

**Recommendation (not a decision).** (a) with the refresh token in an `HttpOnly` cookie and the access
token in memory, because it avoids `localStorage` token theft while keeping the API stateless for reads.

**Blocked work.** `/api/auth/*` implementation, `sessions` table shape, frontend auth state handling.
The API contract documents both `POST /api/auth/logout` and `POST /api/auth/refresh` conditionally
("if applicable to the chosen model") for exactly this reason.

---

## ADR-018
### Subscription and entitlement behavior — **ACCEPTED**

**Context.** Premium tiers are planned but not designed. Gating logic retrofitted later is expensive
and error-prone.

**Decision.** The entitlement interface and its call sites exist **before** any premium feature. The
initial policy is that the **free plan grants every currently implemented feature**. Entitlement is
evaluated independently of account status and roles, and never overrides them. Domain and Application
never import a payment provider SDK. Billing is out of scope.

**Consequences.** `IEntitlementService.check()` returns a decision object with a reason and source, so
policy changes do not change callers. Every premium-capable use case must call it — a missing call is a
review blocker. Because everything is allowed at launch, tests must assert the *call happens*, not just
that the result is `True`.

---

## ADR-019
### Feature flag storage and evaluation — **ACCEPTED**

**Context.** Operational switches (kill switches, staged rollout) are needed, and hardcoded booleans in
business logic are unmaintainable and unauditable.

**Decision.** Flags live in the `feature_flags` table with `key`, `description`, `enabled`,
`default_value`, `updated_by`, `updated_at`. Business code reads them through
`IFeatureFlagRepository`. Unknown key ⇒ documented default; money-moving capabilities default to off.
Every change is audited (`admin_actions` + `feature_flag.changed` event).

**Consequences.** Flag reads add a dependency to use cases; cache with an explicit invalidation
strategy when performance requires it. A flag is not an entitlement (see ADR-018) — both must pass.

---

## ADR-020
### Observability and error tracking — **DECISION REQUIRED**

**Context.** A trading simulator needs to explain what happened. Structured logs are planned; metrics,
tracing, and error aggregation are not chosen.

**Options.** (a) Structured JSON logs only, with `correlation_id`; (b) logs + Prometheus metrics;
(c) logs + metrics + OpenTelemetry tracing; (d) a hosted error tracker.

**Recommendation (not a decision).** (a) now, (b) when there is something to measure. **No external
observability service is to be added without this decision.**

**Interim commitment.** Every log line carries `correlation_id` and `user_id` where applicable, and
secrets are redacted (`docs/SECURITY.md` §7).

---

## ADR-021
### License — **DECISION REQUIRED**

**Context.** The repository has no `LICENSE` file. Without one, the default is "all rights reserved",
which may or may not be intended.

**Options.** MIT, Apache-2.0, proprietary/no license, or private-repo-only.

**Action.** PO to decide and add `LICENSE`. No license file has been created, because inventing one
grants rights the owner may not intend.

---

## ADR-022
### Admin role provisioning — **DECISION REQUIRED**

**Context.** Admin access must be granted somehow, and the grant mechanism is itself a security
surface.

**Options.** (a) Manual SQL/seed script run by an operator; (b) an existing admin promotes a user via
`POST /api/admin/users/{userId}/roles`; (c) an env-var allowlist of emails checked at login.

**Open sub-questions.** Are there multiple admin levels (support vs super-admin)? Can admins read other
users' PII? Is there a break-glass procedure? Are admin actions always audited (yes — that part is
non-negotiable)?

**Recommendation (not a decision).** (a) for the first release, with (b) added later and fully audited.
(c) is discouraged: env-var allowlists drift and are invisible in the audit trail.

**Note.** The endpoint `POST /api/admin/users/{userId}/roles` is documented in `docs/API.md` as
`PROPOSED — DECISION REQUIRED` and must not be implemented until this is resolved.

---

## ADR-023
### Contract sizing and quantity units — **DECISION REQUIRED**

**Context.** "Buy 1 BTC" and "buy 1 contract" are different products. The unit determines precision,
notional calculation, and what the user sees.

**Options.** (a) Quantity is base-asset units (BTC), notional = qty × price; (b) quantity is contracts
with a fixed contract size (e.g. 0.001 BTC/contract); (c) quantity is quote-currency notional.

**Open sub-questions.** Per-instrument contract size; minimum quantity and step; whether the UI shows
base or contracts; how `quantity_scale` is enforced.

**Recommendation (not a decision).** (a) for a simulator — users think in BTC — with per-instrument
`quantity_scale` and `min_quantity`. But this must be confirmed before the order schema is implemented,
because (b) changes the meaning of every stored quantity.

---

## ADR-024
### Margin mode: isolated vs cross — **DECISION REQUIRED**

**Context.** Isolated margin caps loss per position to its allocated margin. Cross margin shares the
whole account balance across positions.

**Options.** (a) Isolated only; (b) cross only; (c) user-selectable per position.

**Open sub-questions.** If both, how is collateral allocated in cross mode? Does liquidation in cross
mode liquidate all positions? How does `positions.margin_mode` interact with `reserved_margin` ledger
postings?

**Recommendation (not a decision).** (a) for the first release — it is far easier to reason about and
to test — with the `margin_mode` column present so (c) is additive.

**Consequences.** The ledger's reserved-margin postings differ between modes. Implementing one mode
without deciding is the failure case this ADR exists to prevent.

---

## ADR-025
### Frontend data fetching and state management — **PROPOSED**

**Context.** The frontend needs a consistent way to fetch, cache, and invalidate server state without
letting UI state become authoritative.

**Options.** (a) Next.js server components + route handlers for reads, with client fetching for
mutations; (b) a client cache library (e.g. TanStack Query); (c) hand-rolled `fetch` in client
components.

**Proposed default.** (b) for interactive trading views, with server components for initial page data.
Server state is cached with short, explicit stale times; financial data is never optimistically treated
as final — a mutation invalidates and refetches rather than assuming success.

**Consequences.** Person B owns this decision within `frontend/`; it does not affect the API contract.
Recorded here so the choice is explicit rather than emergent.

---

## How to add an entry

1. Propose it in your own directory (`backend/docs/proposals/` or `frontend/docs/proposals/`).
2. Include: title, status, owner, context, options with trade-offs, recommendation, consequences.
3. A human merges it here and, if accepted, updates the affected documents (`docs/API.md`,
   `docs/DATABASE.md`, `docs/ARCHITECTURE.md`) in the same change.
4. Superseded entries are not deleted; they are marked `SUPERSEDED by ADR-0xx`.
