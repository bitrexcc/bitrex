# AGENTS.md — Bitrex repository operating rules

This file is the entry point for **every** AI agent (and human) working in this repository.
Read it in full before you read code, plan work, or write files.

Mandatory reading order before implementation work:

1. `AGENTS.md` (this file)
2. `/docs/API.md` — the authoritative API contract
3. `/docs/ARCHITECTURE.md` — layers, ports, events, ledger, replay
4. The subsystem docs relevant to your task (`/docs/DATABASE.md`, `/docs/SECURITY.md`, `/docs/ADMIN.md`, `/docs/DEVELOPMENT.md`, `/docs/DECISIONS.md`)
5. `backend/AGENTS.md` or `frontend/AGENTS.md` for your own workspace

---

## 1. What Bitrex is

Bitrex is a **crypto futures paper-trading simulator**. Balances are virtual. No real money, no
real orders, no exchange connectivity that can move funds. It is not now — and must never be
presented as — a real-money exchange, broker, or investment service.

**Current status: foundation only.** No authentication, trading engine, ledger implementation,
market data integration, admin backend, or UI feature exists. Do not describe planned behaviour as
if it works.

---

## 2. Directory ownership (hard rules)

There are two developers, each with their own AI agent:

| Path | Owner | Who may create/modify/delete |
| --- | --- | --- |
| `AGENTS.md`, `README.md`, `.gitignore`, `.editorconfig`, `.gitattributes`, root config | Foundation / human maintainers | Foundation agent or human **only** |
| `docs/**` (all shared documentation) | Foundation / human maintainers | Foundation agent or human **only** |
| `backend/**` | Person A (backend agent) | Person A's agent **only** |
| `frontend/**` | Person B (frontend agent) | Person B's agent **only** |

Rules that follow from the table:

- A backend agent may **only** create or edit files under `backend/`.
- A frontend agent may **only** create or edit files under `frontend/`.
- Neither agent may edit the other's workspace, root-level shared documentation, or shared root
  configuration. This includes "small" edits, drive-by tidy-ups, and reformatting.
- Neither agent may silently change an API contract, a shared convention, a shared data model, an
  environment variable name, or an error code.
- Reading anything outside your workspace is allowed and encouraged. Writing is not.
- Root files and `docs/**` are maintained on request by the foundation/human maintainers. If you
  believe they are wrong, follow §3 instead of editing them.

If a task appears to require editing files outside your ownership, **stop and escalate**. Do not
"temporarily" cross the boundary.

---

## 3. Shared change protocol (API contracts, conventions, cross-cutting behaviour)

When shared work is needed:

1. **Do not implement the shared change unilaterally.** Backend-only or frontend-only
   implementations of an unagreed contract are how fake endpoints and contradictory schemas appear.
2. Write a short change request in your own workspace:
   `backend/change-requests/YYYY-MM-DD-<slug>.md` or `frontend/change-requests/YYYY-MM-DD-<slug>.md`.
   See `backend/change-requests/README.md` for the template.
3. The change request must state: the affected contract section in `docs/API.md`, the proposed
   change, why it is needed, requested/removed/renamed fields with types, error-code impact,
   migration/compatibility impact, and which side (backend or frontend) must ship first.
4. Get explicit human agreement (or the maintaining agent's agreement) and have `docs/API.md`
   updated **first**, in the same change wave, before either side implements against it.
5. Only then implement. Implementation must match the updated contract exactly.
6. `docs/DECISIONS.md` is the register for choices with consequences. If your change resolves or
   opens an architecture decision, request an entry instead of inventing a policy.

A change request is not an authorization. Until the contract document says otherwise, the current
contract stands.

---

## 4. General engineering rules

- Read the documents in the reading order above before implementation.
- Keep changes focused on the assigned scope. One task, one coherent change.
- Do not introduce unrelated refactors, renames, dependency upgrades, or formatting sweeps.
- **Never invent** API endpoints, request/response fields, error codes, environment variables,
  database columns, event types, feature-flag keys, or business rules. If it is not documented and
  not required by an accepted decision, it does not exist yet.
- Document any shared-contract change **before** implementing it (§3).
- Add tests for behaviour you introduce. Tests must assert real behaviour.
- **Never claim that a command, test, lint, type check, build, or migration ran unless you actually
  executed it in this session and saw the result.** Report failures verbatim. Report skipped checks
  as skipped.
- Never commit, amend, push, rebase, force-push, or rewrite Git history unless explicitly
  instructed by a human.
- Never expose secrets or real credentials: not in code, commits, tests, fixtures, logs, docs,
  screenshots, or your own output. Use placeholder values from `.env.example`.
- Never add a dependency, service, or infrastructure component that is not already declared in the
  stack or explicitly approved. No Redis, Kafka, Kubernetes, payment providers, exchange SDKs, or
  hosted services at this stage.
- Prefer the smallest change that satisfies the task. Delete nothing you did not create.
- When the contract is ambiguous, mark it **PROPOSED — DECISION REQUIRED** and escalate. Do not
  guess in code.

---

## 5. Architecture rules (backend)

The backend follows a strict four-layer architecture. Dependencies point **inwards only**.

```text
Presentation ──→ Application ──→ Domain
Infrastructure ──→ Application/Domain abstractions (implements, never imported by inner layers)
Domain ──→ Domain + Python standard library only
```

| Layer | Owns | Must not |
| --- | --- | --- |
| `domain/` | Entities, value objects, domain events, domain exceptions, policies/invariants, pure domain services | Import FastAPI, SQLAlchemy, Pydantic **transport** models, DB clients, HTTP clients, external SDKs, or any other layer |
| `application/` | Use cases, commands/queries, application-owned ports (interfaces), DTOs where appropriate, transaction and orchestration boundaries | Import `infrastructure/` or `presentation/`; import FastAPI request/response objects |
| `infrastructure/` | Persistence mappings, repository implementations, market data/auth/entitlement adapters, event store, external integrations | Be imported by `domain/` or `application/` |
| `presentation/` | FastAPI app setup, routes, request/response schemas, auth dependencies, error→HTTP mapping, DI wiring | Contain business logic, financial arithmetic, or direct SQL |

Non-negotiable consequences:

- Domain purity is not advisory. `python -m tools.check_architecture` (in `backend/`) enforces it.
- Application defines the ports; infrastructure implements them; presentation wires them. Dependency
  inversion via constructor injection, never module-level singletons that reach into infrastructure.
- HTTP handlers translate and delegate. A handler that computes PnL, fees, margin, liquidation
  prices, or entitlement decisions is a defect, even if it "works".
- Unit of work and transaction boundaries belong to application, not to route functions.

---

## 6. Financial correctness (non-negotiable)

- Monetary values, prices, quantities, fees, funding, margin, PnL and liquidation calculations use
  Python `Decimal` with an explicit quantisation policy. **`float` is forbidden** for any of these
  — including in tests, fixtures, and "quick" calculations.
- Persist monetary values with PostgreSQL `NUMERIC`. Never `REAL`/`DOUBLE PRECISION`/`FLOAT`.
- Never convert through `float` to "clean up" a value. Parse decimal strings, not floats.
- Every financial value carries an explicit scale/rounding rule. Rounding policy must be documented
  (`docs/DATABASE.md`, `docs/DECISIONS.md`) before financial logic is written, and applied
  consistently on both sides of the API boundary.
- **Balances are derived, never updated in place.** The append-only ledger is the accounting source
  of truth; balances are rebuildable projections. Corrections are compensating entries, never edits
  or deletes of posted history.
- Never trust client-supplied values for balances, equity, PnL, margin, leverage limits, mark
  prices, fees, order status, entitlements, or authorization. The backend recomputes everything.
- Quantities and prices must be validated against instrument precision (tick size / step size),
  minimum notional, and leverage limits on the backend.
- If a financial rule is not decided, mark it **PROPOSED — DECISION REQUIRED** and do not ship it.
  `docs/DECISIONS.md` tracks the open financial decisions.

---

## 7. Event-driven rules

- Every meaningful business state transition emits a **domain event** (order accepted, fill
  recorded, position opened/closed, ledger transaction posted, user blocked, flag changed, …).
- Events are persisted to the append-only `events` table in the **same transaction** as the state
  change they describe.
- Each event carries: `eventId` (stable identity), `eventType`, `schemaVersion`, `aggregateType`,
  `aggregateId`, a per-aggregate monotonic `aggregateVersion`/`sequence`, `occurredAt`,
  `recordedAt`, `correlationId`, `causationId`, optional `userId`, optional idempotency/dedup key,
  and a versioned JSON payload.
- Domain code defines events as pure data. It does not know about the event store, JSONB, or
  serialisation framework specifics; persistence lives behind an `IEventStore` port.
- Design replay and idempotency explicitly: consumers must be able to re-consume safely, and
  handlers must tolerate duplicates (dedup on `eventId` / idempotency key).
- **Do not claim that an append-only event log alone guarantees deterministic replay.** Replay is
  deterministic only if payloads are complete, ordering is well-defined per aggregate, handlers are
  pure w.r.t. their inputs, and external inputs (market data, clock) are themselves recorded.
  `docs/ARCHITECTURE.md` documents these limits; keep them honest.
- Never mutate or delete a persisted event. Corrections are new events that supersede.

---

## 8. Entitlements and feature flags

- Pre-mediated, premium-capable actions call
  `IEntitlementService.check(userId, featureKey) -> EntitlementDecision` **in the application layer,
  before execution**. No ad-hoc `if user.is_pro` checks in handlers.
- Initial implementation policy: the free plan allows every currently implemented feature
  (`docs/DECISIONS.md`, ADR-0018). This is a policy of the entitlement implementation, **not** a
  reason to skip the check.
- Subscription entitlement, authentication, authorization, account security status (blocked,
  suspended), and risk controls are **independent** concerns. An entitlement check never replaces an
  authorization or block check, and a block never silently changes a subscription record.
- Feature flags are **database-backed** rows (`feature_flags`), not hardcoded booleans, not env
  vars, not code branches. Flags have safe defaults (fail closed for premium-only behaviour,
  fail open only for explicitly non-monetary diagnostics), ownership metadata, and an audit trail
  for every change.
- Billing and payment processing are **out of scope** for this stage. Domain and application must not
  import a payment provider SDK, ever; future providers sit behind an infrastructure adapter.

---

## 9. Security rules

- The backend is the **sole authority** for authentication and authorization.
- Every `/api/admin/*` endpoint enforces the admin role **on the backend** for every request.
  Frontend route hiding, hidden buttons, and client-side guards are not authorization.
- Validate every external input at the boundary (schema validation plus domain invariants).
- Passwords: never stored in plaintext, never logged, never echoed. Use a memory-hard password hash
  (Argon2id) behind a port; the choice is recorded in `docs/SECURITY.md`.
- Tokens and secrets: never in logs, error payloads, analytics, fixtures, or the repository. Use
  `.env.example` placeholders only.
- Use generic authentication errors (e.g. `INVALID_CREDENTIALS`) that do not reveal whether an email
  exists, whether a password was close, or whether an account is blocked.
- Rate limiting, secure token storage/rotation/revocation, and audit logging must be designed (see
  `docs/SECURITY.md`) before the corresponding endpoints are implemented.
- Log admin and other security-sensitive actions with actor, target, action, timestamp, outcome and
  correlation ID — and **redact** passwords, tokens, session secrets, API keys, and personal data
  that is not needed for the audit purpose.
- Client-side code never receives secrets, database credentials, or privileged tokens.

---

## 10. Frontend rules

- **No** trading, risk, balance, PnL, margin, fee, or liquidation logic in React components,
  hooks, or utilities. The backend is authoritative; the UI renders what the API returns.
- Consume only documented endpoints from `docs/API.md`. Do not call undocumented paths.
- Do not create mock production endpoints, do not stub a successful API response, and never
  fabricate market prices or balances that look like real data. Test doubles live only in tests and
  are clearly labelled.
- Separate concerns: API clients and types in `lib/api/` + `types/`, feature logic in `features/`,
  presentational components in `components/`, routes in `app/`.
- Admin pages live under `frontend/app/admin/`. Admin visibility is a UX convenience; the API and
  the backend enforce access.
- UI state (optimistic updates, cached queries, local toggles) is **never** the authoritative source
  of financial state. Server responses win; reconcile explicitly.
- Handle loading, empty, error, unauthorized and forbidden states explicitly for every data view.
- Neither client nor UI may access a database directly. Ever.

---

## 11. Testing and verification expectations

- Backend: domain invariants, application use cases, port contract tests, API validation,
  authorization (especially admin endpoints), ledger immutability/accounting, Decimal precision,
  event persistence/replay, idempotency and concurrency, liquidation and risk boundaries.
- Frontend: component and page behaviour, API client behaviour, loading/empty/error states,
  auth/admin presentation, contract compatibility, accessibility.
- Do not add tests that assert nothing, tests that assert a mock was called as a proxy for
  behaviour, or "smoke" tests whose only purpose is a green CI badge.
- Run the checks that your change actually affects. If you cannot run something, say so plainly and
  explain why.
- Report results exactly: command, outcome, and any failure output. "Should pass" is not a result.

---

## 12. Git and workflow

- Work on a topic branch. Keep commits small and coherent.
- Conventional Commits style: `feat(backend): …`, `fix(frontend): …`, `docs: …`, `chore: …`.
- Never commit secrets, generated artifacts, coverage output, local databases, or `node_modules`.
- Never rewrite history, never force-push, never commit on someone else's branch.
- Do not commit unless instructed. Do not open PRs or push unless instructed.
- PRs that change shared contracts must link the coordinated `docs/API.md` change.
- Rebase/merge policy and review expectations: `docs/DEVELOPMENT.md`.

---

## 13. Documentation map and update duties

| Document | Purpose | Owner |
| --- | --- | --- |
| `README.md` | Project overview, status, structure, quickstart pointers | Foundation |
| `AGENTS.md` | This rulebook: ownership, architecture, safety | Foundation |
| `docs/API.md` | Authoritative API contract (endpoints, schemas, errors, pagination) | Foundation, on coordinated request |
| `docs/ARCHITECTURE.md` | Components, layers, ports, events, ledger, replay, testing strategy | Foundation |
| `docs/DATABASE.md` | Proposed PostgreSQL schema, keys, indexes, immutability, migrations | Foundation |
| `docs/ADMIN.md` | Admin panel specification and its API dependencies | Foundation |
| `docs/DEVELOPMENT.md` | Setup, tooling, commands, migration and PR workflow | Foundation |
| `docs/SECURITY.md` | AuthN/AuthZ boundaries, secrets, audit, redaction | Foundation |
| `docs/DECISIONS.md` | ADR register, including open decisions | Foundation |

If code and documentation disagree, the documentation defines the intended system and the code is a
defect — or the documentation is stale and needs a coordinated update. Either way: escalate, do not
improvise.

---

## 14. Explicitly out of scope right now

No application features are to be implemented at this stage: no authentication, no trading engine,
no order execution, no positions, no liquidation, no market data integration, no admin backend, no
dashboard. Placeholders stay non-functional. Do not add "temporary" implementations of the above
behind flags, and do not add adapters that pretend to be real integrations.

---

## 15. How to report finished work

State:

1. Files/directories created or modified (scoped to your ownership).
2. What behaviour changed — or explicitly, that this is scaffolding/contract-only.
3. Commands actually executed with their real results.
4. Checks you could not run, and why.
5. Any contract questions, new `PROPOSED — DECISION REQUIRED` items, or change requests opened.
6. Confirmation that nothing outside your ownership was touched, and that no unverified claim is
   being made.
