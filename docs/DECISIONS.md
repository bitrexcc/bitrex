# Architecture decision register

Every entry has a status. Nothing becomes final because a document says so; only a human with the
stated responsibility can accept a decision.

Status vocabulary:

- **ACCEPTED** — the scaffold is built on it; changing it is a real migration, not a preference.
- **PROPOSED** — a concrete default chosen so the scaffold is coherent. Valid until challenged or
  replaced by an accepted decision; implementation must not treat it as immutable.
- **DECISION REQUIRED** — genuinely open; no implementation may assume an answer. Code touching it
  must be blocked, marked, or written behind a policy object that has no default.

Responsibility column values: **Foundation** (this scaffold), **Person A** (backend owner),
**Person B** (frontend owner), **Both** (must agree), **Product owner** (human sponsor).

---

## ADR-0001 — Backend stack

**Status:** ACCEPTED (Foundation) · **Responsible:** Person A · **Decided by:** Foundation default
(no pre-existing stack in repository)

**Context:** The repository contained no code and no stack. A paper-trading simulator needs precise
decimal arithmetic, a typed API surface, and a mature relational persistence story.

**Options:** FastAPI + SQLAlchemy 2 + Alembic + PostgreSQL; Django + DRF; Flask + raw SQL; Node
backend.

**Decision:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL, pytest, Ruff,
mypy. Deployed behind any ASGI server; no framework is installed beyond what the project declares in
`backend/pyproject.toml`.

**Consequences:** Strong typing and decimal support; explicit dependency injection keeps ports clean.
Additional work to define request/response schemas separately from ORM models (intentional, prevents
leakage). Async is available but not mandated.

---

## ADR-0002 — Frontend stack

**Status:** ACCEPTED (Foundation) · **Responsible:** Person B

**Context:** No frontend existed. Requirements are an application-like dashboard with server-driven
state and strict typing.

**Options:** Next.js App Router; Vite + React SPA; Astro; SvelteKit.

**Decision:** Next.js (App Router), React, TypeScript in strict mode, ESLint, Prettier. Presentation
only; the API is the single source of truth for all financial state.

**Consequences:** Server components can reduce client bundle, but no financial logic may move
server-side in the app — that belongs in the backend. Route protection in the frontend is a UX
convenience only.

---

## ADR-0003 — API style and contract ownership

**Status:** ACCEPTED (Foundation) · **Responsible:** Both

**Context:** Two agents implement the two halves independently; an unowned contract becomes
contradictory in days.

**Decision:** REST/JSON under `/api/`, versioned by additive evolution (no `/v2` until necessary).
`docs/API.md` is the authoritative human-readable contract. FastAPI's generated OpenAPI document will
be the machine-readable projection once endpoints exist; it must not contradict `docs/API.md`.
Response envelopes, error codes and cursor pagination are defined centrally in `docs/API.md`.

**Consequences:** Frontend can implement typed clients from documentation today. Contract changes
cost a coordination cycle — deliberately.

---

## ADR-0004 — Package and toolchain management

**Status:** ACCEPTED (Foundation) · **Responsible:** Person A (Python), Person B (Node)

**Decision:** `uv` for Python dependency resolution, virtualenv management and command execution
(`uv sync`, `uv run …`), with `backend/pyproject.toml` as the single source of dependency truth. `npm`
with a committed `package-lock.json` for the frontend. No additional package managers.

**Consequences:** Lockfiles are committed; CI and local runs use the same resolution. Upgrading
dependencies is an explicit, reviewed change.

---

## ADR-0005 — Authentication and session strategy

**Status:** PROPOSED — DECISION REQUIRED · **Responsible:** Person A, approved by Product owner

**Context:** Sessions or refresh tokens must be chosen before `docs/DATABASE.md` auth tables are
implemented; the API contract depends on it.

**Options:**
1. Short-lived JWT access token (15 min) + opaque refresh token, rotated on every use, stored hashed
   in `refresh_tokens`, revocable per session (`sessions` row per login/device).
2. Long-lived server-side session cookie only (no bearer tokens) — simpler, but cross-origin and
   non-browser clients need extra work.
3. Access token only, no refresh — poor UX, no revocation story.
4. Third-party identity provider — rejected for paper trading: external dependency and privacy cost
   with no benefit.

**Proposed default (option 1):** access token held in memory on the client (not `localStorage`),
refresh token in a `HttpOnly`, `Secure`, `SameSite=Lax` cookie scoped to `/api/auth`; refresh rotation
with reuse detection revoking the whole token family; logout revokes the session.

**Consequences:** Requires strict CORS/origin policy and CSRF consideration for cookie-based refresh.
Refresh-token reuse must be treated as a security event and audited.

---

## ADR-0006 — PostgreSQL and migration strategy

**Status:** ACCEPTED (Foundation) · **Responsible:** Person A

**Decision:** PostgreSQL 16+ as the only datastore. Schema changes via Alembic, one linear migration
history, forward-only, no destructive edits to applied migrations. Financial and event tables use
`NUMERIC`, `TIMESTAMPTZ`, `JSONB`, partial indexes and triggers as documented in `docs/DATABASE.md`.

**Consequences:** Tests must run against real PostgreSQL. Migration authoring is part of the feature
PR, not a follow-up.

---

## ADR-0007 — Monetary representation and precision

**Status:** PROPOSED · **Responsible:** Both (backend authority), approved by Product owner

**Context:** Floating point is forbidden; scale and rounding still need explicit policies.

**Proposed default:** Python `Decimal` everywhere in domain/application and decimal **strings** on
the wire; PostgreSQL `NUMERIC(38,18)` as a uniform storage scale (a ceiling, not a business
precision). Per-instrument `price_tick`, `quantity_step`, `min_notional`, and per-asset
`settlement_decimals` define business quantisation. Rounding: `ROUND_HALF_UP` for display and
charges, `ROUND_DOWN` for quantities sent to the engine, and every computation states its rounding
point. Alternative considered: integer minor units (scaled bigint) — stronger exactness, more
mapping code; revisit if performance or storage demands it.

**Consequences:** Must document, per computation, where rounding happens (fees, funding, PnL,
liquidation). Mixing scales across tables is a defect.

---

## ADR-0008 — Position model: one-way vs hedge

**Status:** DECISION REQUIRED · **Responsible:** Product owner, with Person A

**Context:** Determines uniqueness constraints, close semantics, and UI affordances.

**Options:** (a) One-way/net per instrument — one position per user+instrument, opposite orders
reduce/close; simple for beginners. (b) Hedge mode — long and short simultaneously per instrument,
distinct position keys.

**Proposed default for scaffolding:** one-way/net. Schema is written so hedge mode is an additive
change (`position_side` in the unique key, `position_mode` on the user/account).

**Consequences:** Blocks implementation of order matching, position aggregation, and
`POST /api/positions/{positionId}/close` semantics. No trading code may be written until decided.

---

## ADR-0009 — Margin mode: isolated vs cross

**Status:** DECISION REQUIRED · **Responsible:** Product owner with Person A

**Options:** Isolated margin per position (bounded loss, simple liquidation); cross margin across the
account (shared collateral, higher capital efficiency, complex liquidation ordering).

**Proposed default:** isolated for the first release, with `margin_mode` persisted on positions so
cross can be added without a rewrite.

**Consequences:** Determines the requirements formula, liquidation procedure, and the admin views of
risk. Untestable until ADR-0012 is decided.

---

## ADR-0010 — Contract sizing and quantity units

**Status:** DECISION REQUIRED · **Responsible:** Product owner with Person A

**Options:** Quantity expressed in base-asset units with a 1:1 contract multiplier ("BTC"); fixed
contract value per instrument (inverse/linear contracts); USD-notional sizing with derived base
quantity.

**Proposed default:** linear contracts, quantity in base-asset units, `contract_multiplier = 1`
stored on `instruments` so other models remain possible.

**Consequences:** Affects notional, fee and PnL formulas, and how the frontend renders size inputs.

---

## ADR-0011 — Mark price vs last traded price

**Status:** DECISION REQUIRED · **Responsible:** Product owner with Person A

**Context:** Unrealized PnL and liquidation triggers must be computed from one clearly defined price.

**Options:** Mark price (index-derived, manipulation resistant — requires provider support); last
traded price (simple, spike-prone); mid-price of a synthetic order book.

**Proposed default:** mark price where the provider supplies it, falling back to last price with an
explicit `price_source` field and a stale-price guard. Liquidation and margin checks never mix
sources within one evaluation.

**Consequences:** If no provider supplies mark price, the fallback becomes the de-facto policy and
must be documented as such — including its manipulation risk.

---

## ADR-0012 — Initial and maintenance margin policy

**Status:** DECISION REQUIRED · **Responsible:** Product owner with Person A

**Options:** Flat initial margin rate per instrument; leverage-tiered MMR brackets; portfolio-margin
model (out of scope).

**Proposed default:** per-instrument `max_leverage` with tiered maintenance-margin brackets stored in
a configuration table (`margin_tiers`), no hardcoded constants. Formula and rounding are documented
before implementation.

**Consequences:** Blocks liquidation logic, risk checks, and the "available margin" figure shown to
users.

---

## ADR-0013 — Fee model

**Status:** DECISION REQUIRED · **Responsible:** Product owner with Person A

**Options:** Flat taker/maker bps; tiered by 30-day volume; zero fees for the free plan (must not be
hardcoded — it is an entitlement/config decision).

**Proposed default:** maker/taker bps per instrument with a documented rounding point, fees posted to
the ledger at fill time. Fee revenue is a ledger transaction, not a mutable counter.

**Consequences:** Fee rounding affects ledger determinism; changing the model later requires
compensating entries rather than rewriting history.

---

## ADR-0014 — Funding-rate simulation

**Status:** DECISION REQUIRED · **Responsible:** Product owner with Person A

**Options:** No funding; fixed funding interval with a constant rate; synthetic funding derived from
perp-vs-spot basis; provider-supplied historical rates for replay.

**Proposed default:** none until a provider and interval policy are chosen; schema supports
`funding_payments` without assuming a formula. If implemented, funding posts as a zero-sum ledger
transaction through `SYSTEM:FUNDING_CLEARING`.

**Consequences:** Funding changes long-run simulated PnL; it must be reproducible in replay.

---

## ADR-0015 — Liquidation execution and bankruptcy handling

**Status:** DECISION REQUIRED · **Responsible:** Product owner with Person A (and a security review)

**Options:** Full liquidation at mark price when maintenance margin is breached; partial
(deleveraging) liquidation; auto-deleveraging against profitable accounts.

**Proposed default:** full liquidation at mark price, with insurance-fund absorption of negative
equity and a documented bankruptcy-price convention. No auto-deleveraging in v1.

**Consequences:** Requires `SYSTEM:INSURANCE_FUND`, a liquidation event type, and explicit
idempotency so a retried liquidation cannot run twice.

---

## ADR-0016 — Ledger account model

**Status:** PROPOSED — DECISION REQUIRED (account taxonomy) · **Responsible:** Person A with Product
owner

**Proposed default:** double-entry append-only ledger with per-user accounts
(`COLLATERAL`, `RESERVED_MARGIN`, `REALIZED_PNL`) and system contra-accounts
(`SYSTEM:VIRTUAL_MINT`, `SYSTEM:FEE_POOL`, `SYSTEM:INSURANCE_FUND`, `SYSTEM:FUNDING_CLEARING`).
Every `ledger_transaction_id` sums to zero. Balances are projections; corrections are compensating
entries. Unrealized PnL is never a ledger entry.

**Options considered:** single-entry balance column (rejected: unauditable, no history); event
sourcing only with no separate ledger (rejected: conflates event replay with accounting); ledger as
derived view of events (deferred: possible later if event payloads are complete).

**Consequences:** More rows and a projection table, in exchange for auditability and rebuildability.

---

## ADR-0017 — Event ordering, identity and replay guarantees

**Status:** PROPOSED (ordering scheme accepted in principle) · **Responsible:** Person A

**Decision so far:** Events are immutable, UUID-identified, schema-versioned, appended in the same
transaction as the state change, with per-aggregate `aggregate_version` and a global `sequence`.
Consumers dedupe on `eventId` and must be idempotent.

**Explicitly not guaranteed:** global sequence order equals business order; replay is deterministic
by default; external inputs are reconstructible. Deterministic replay requires recorded market data
and clock, complete payloads, and pure handlers — and will be tested per scenario, not assumed.

**Consequences:** Any future projection/read model is rebuildable from events plus recorded inputs,
with the caveats documented in `docs/ARCHITECTURE.md` §5.

---

## ADR-0018 — Entitlements: free plan allows all implemented features

**Status:** ACCEPTED (policy) · **Responsible:** Product owner

**Context:** Premium structure must be designed in before premium features exist, without gating work
that is not yet built.

**Decision:** `IEntitlementService.check(userId, featureKey)` is called by every premium-capable use
case from the first implementation. The initial implementation resolves **all** feature keys as
allowed for the free plan, subject to account status and security restrictions. Entitlement is
distinct from authentication, authorization, account blocking, and risk controls.

**Consequences:** The interface exists before plans are sold; adding a paid plan later is a policy
and configuration change, not a refactor. Billing remains out of scope.

---

## ADR-0019 — Idempotency strategy

**Status:** PROPOSED · **Responsible:** Person A, agreed with Person B

**Proposed default:** `Idempotency-Key` header required on state-changing money-adjacent POSTs
(`POST /api/orders`, close position, admin block/unblock, flag mutation). Keys are scoped per user +
route, stored with a hash of the request body and the stored response; replaying the same key with the
same body returns the original response (`200`/`201` with `Idempotent-Replay: true`); the same key with
a different body returns `409 IDEMPOTENCY_KEY_REUSED`. Keys expire after 24 hours.

**Consequences:** Retries become safe; requires a table (`idempotency_keys`) and a unique constraint.
Order creation additionally uses a client order ID (`clientOrderId`) as a natural business key.

---

## ADR-0020 — Real market-data provider

**Status:** DECISION REQUIRED · **Responsible:** Product owner with Person A

**Options:** A public exchange REST/WebSocket feed; an aggregator/index service; a recorded dataset
for offline simulation only.

**Constraints:** Licensing/terms of use, rate limits, mark-price availability, historical data for
replay, no exchange SDK leaking into domain or application, no trading permissions (read-only keys at
most).

**Consequences:** Blocks real price display, realistic PnL, and liquidity assumptions. Until chosen,
the deterministic provider is the only implementation, and it must be clearly labelled as test data.

---

## ADR-0021 — Real-time transport for prices and account updates

**Status:** DECISION REQUIRED · **Responsible:** Both

**Options:** Short polling (simplest, adequate for a learning simulator); Server-Sent Events
(one-way push, simple infra); WebSockets (bidirectional, more complex state and auth).

**Proposed default:** polling for the first iteration, with a documented refresh interval and ETag/
`updatedAt` handling; revisit when market data becomes push-based. No WebSocket infrastructure is to
be added pre-emptively.

**Consequences:** Affects frontend data-layer design and backend endpoint shape (batch endpoints vs
streams). The API contract currently assumes polling.

---

## ADR-0022 — Admin role provisioning

**Status:** DECISION REQUIRED · **Responsible:** Product owner with Person A

**Options:** (a) Seeded role grant via migration/CLI for named accounts — no self-service; (b) an
out-of-band `ADMIN_BOOTSTRAP_EMAILS` env allowlist applied at first login; (c) a separate admin
identity provider.

**Proposed default:** (a) seeded `user_roles` grant through an explicit CLI command, logged in
`admin_actions`. No endpoint grants admin. Env allowlists are rejected as a standing authorization
source because they silently grant power to whoever controls the environment.

**Consequences:** Requires a documented bootstrap procedure in `docs/SECURITY.md` and an
admin-access review step. Until decided, no admin endpoint may be implemented.

---

## ADR-0023 — Subscription and billing behaviour

**Status:** PROPOSED · **Responsible:** Product owner

**Decision:** Plans and subscriptions are modelled in the database (`plans`, `plan_features`,
`subscriptions`) independently from feature flags. No payment provider integration at this stage; no
billing SDK in domain or application. The free plan is the only plan initially.

**Consequences:** `GET /api/plans` and `GET /api/subscription` can be implemented without payments;
upgrade flows are out of scope and must not be invented in the contract.

---

## ADR-0024 — Enforceable architecture boundaries

**Status:** ACCEPTED (Foundation) · **Responsible:** Person A

**Decision:** Layer rules are executable: `backend/tools/check_architecture.py` parses module imports
and fails the build on forbidden edges, with forbidden third-party imports per layer. It runs without
installing dependencies and has fixture tests proving it catches real violations.

**Consequences:** Refactors that cross boundaries fail fast. The rule list must be updated (with a
recorded decision) when a legitimate exception is needed.

---

## ADR-0025 — Frontend types from the OpenAPI document

**Status:** PROPOSED · **Responsible:** Person B with Person A

**Decision:** Once endpoints exist, generate TypeScript types from the backend's OpenAPI document
into `frontend/types/api/`, checked in and regenerated by a documented script. Hand-written types are
limited to view models; they must not redefine wire shapes. `docs/API.md` remains authoritative for
semantics that OpenAPI cannot express (idempotency, entitlement rules, error-code meaning).

**Consequences:** Requires the backend to keep OpenAPI generation healthy and the frontend to
regenerate on contract changes. Until endpoints exist, the frontend holds no wire types at all.

---

## Open decision index

| ADR | Topic | Status | Blocker for |
| --- | --- | --- | --- |
| 0005 | Auth/session strategy | PROPOSED — DECISION REQUIRED | Auth endpoints, `sessions`/`refresh_tokens` |
| 0007 | Money precision/rounding | PROPOSED | Any financial computation |
| 0008 | One-way vs hedge positions | DECISION REQUIRED | Orders, positions, close semantics |
| 0009 | Isolated vs cross margin | DECISION REQUIRED | Risk, liquidation |
| 0010 | Contract sizing | DECISION REQUIRED | Notional, fees, PnL, UI size input |
| 0011 | Mark vs last price | DECISION REQUIRED | Unrealized PnL, liquidation |
| 0012 | Margin policy | DECISION REQUIRED | Liquidation, risk checks |
| 0013 | Fee model | DECISION REQUIRED | Ledger fee entries |
| 0014 | Funding simulation | DECISION REQUIRED | Funding ledger entries |
| 0015 | Liquidation/bankruptcy | DECISION REQUIRED | Liquidation engine |
| 0016 | Ledger account taxonomy | PROPOSED | Ledger implementation |
| 0017 | Event replay guarantees | PROPOSED | Projections, admin event views |
| 0018 | Free-plan entitlement policy | ACCEPTED | — (enables gating work) |
| 0019 | Idempotency | PROPOSED | Order creation, admin actions |
| 0020 | Market-data provider | DECISION REQUIRED | Real prices, replay data |
| 0021 | Real-time transport | DECISION REQUIRED | Frontend data layer |
| 0022 | Admin provisioning | DECISION REQUIRED | Admin endpoints |
| 0023 | Subscriptions/billing | PROPOSED | Plans/entitlements UI |
| 0025 | Generated TS types | PROPOSED | Frontend wire types |
