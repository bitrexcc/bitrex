# AGENTS.md — Bitrex Repository Rules for AI Agents

This file is the binding contract for every AI agent (and human developer) working in this repository.
Read it in full before writing any code. It applies to the whole repository unless a more specific
`AGENTS.md` in a subdirectory narrows it.

- Backend agents must also read [`backend/AGENTS.md`](backend/AGENTS.md).
- Frontend agents must also read [`frontend/AGENTS.md`](frontend/AGENTS.md).
- Both must read [`docs/API.md`](docs/API.md) and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## 0. Current state of this repository

**This repository is a foundation scaffold. The application does not exist yet.**

There is no authentication, no trading engine, no order execution, no position management, no
liquidation logic, no ledger implementation, and no market data integration. Directories exist so that
the architecture is unambiguous before implementation starts. Nothing in `backend/src` or `frontend/app`
is a working product.

Never describe unimplemented behavior as working. Never claim a command passed unless you ran it and
saw it pass.

---

## 1. General rules

1. **Read first.** Before implementing anything, read this file, `docs/API.md`,
   `docs/ARCHITECTURE.md`, and the documentation for the subsystem you are touching
   (`docs/DATABASE.md`, `docs/SECURITY.md`, `docs/DECISIONS.md`, `docs/ADMIN.md`).
2. **Stay in scope.** Keep changes focused on the assigned task. Do not perform drive-by refactors,
   renames, dependency upgrades, or formatting sweeps of files you were not asked to touch.
3. **No invented contracts.** Never invent API endpoints, request/response fields, error codes,
   environment variables, database columns, event types, or feature keys. If something is missing,
   add it to `docs/API.md` (or the relevant doc) first, mark it `PROPOSED — DECISION REQUIRED`, and
   ask for coordination.
4. **Document before implementing shared changes.** Any change to a shared contract (API, event
   schema, error codes, env vars, DB schema, feature keys) must be written into the relevant document
   and coordinated per §8 before code is written.
5. **Test future behavior.** New behavior ships with tests. Bug fixes ship with a regression test.
   Do not write tests that assert nothing or that only assert a mock was called for its own sake.
6. **Never fake results.** Do not state that tests, linters, type checks, builds, or migrations
   passed unless you executed them in this session and saw the output. If a check could not be run,
   say so and explain why.
7. **Never touch Git history.** Do not commit, amend, rebase, force-push, tag, or reset unless the
   human explicitly instructed it in this session. Never rewrite published history.
8. **Never expose secrets.** No real credentials, tokens, private keys, API keys, connection strings
   with passwords, or personal data in code, tests, docs, fixtures, logs, or commit messages.
   `.env.example` files contain placeholders only.
9. **No unrequested infrastructure.** Do not add Redis, Kafka, Celery, Kubernetes, Docker Compose
   stacks, payment providers, exchange SDKs, message brokers, or external SaaS dependencies without a
   recorded decision in `docs/DECISIONS.md`.
10. **Fail loudly, not silently.** If a requirement is ambiguous, record the ambiguity and the
    assumption you made. Never resolve a financial ambiguity by guessing in code.

---

## 2. Ownership: two developers, two agents

| Path | Owner | Who may modify |
| --- | --- | --- |
| `backend/**` | **Person A** (backend agent) | Backend agent only |
| `frontend/**` | **Person B** (frontend agent) | Frontend agent only |
| `AGENTS.md` | Shared | Coordination required (see §8) |
| `README.md` | Shared | Coordination required |
| `docs/**` | Shared | Coordination required |
| `.gitignore`, `.editorconfig`, `.gitattributes` | Shared | Coordination required |
| `scripts/**` (repository tooling) | Shared | Coordination required |
| `.github/**` (CI) | Shared | Coordination required |

Hard rules:

- **The backend agent must not create, edit, move, or delete anything under `frontend/`.**
- **The frontend agent must not create, edit, move, or delete anything under `backend/`.**
- Neither agent may modify root-level shared documentation or shared root configuration without
  coordination. This includes `AGENTS.md`, `README.md`, `docs/*`, `.gitignore`, `.editorconfig`,
  `.gitattributes`, `scripts/*`, and `.github/*`.
- Neither agent may delete or rewrite the other team's files, weaken shared rules, or "fix" the other
  side's code to make its own work compile.
- Neither agent may silently change an API contract, a shared convention, or a documented decision.

### Shared-change protocol (§8)

When your task genuinely requires a change outside your ownership boundary:

1. **Stop** before editing the shared file.
2. **Write the proposal** in your own space — for example
   `backend/docs/proposals/2026-01-15-add-order-amend-endpoint.md` (backend) or
   `frontend/docs/proposals/...` (frontend) — containing: what changes, why, the exact diff you
   propose, the impact on the other side, and whether it is backward compatible.
3. **State it explicitly** in your hand-off message: "This requires a change to `docs/API.md`,
   proposal at `<path>`. Not applied."
4. **Wait for the human** to apply or approve it. The human (or the foundation agent acting on the
   human's instruction) is the only party that edits shared root files.
5. Never implement against an unapproved contract. Never make the other side's tests fail by changing
   behavior under them.

If the two sides disagree, the human decides. Record the outcome in `docs/DECISIONS.md`.

---

## 3. Architecture rules (backend)

The backend uses a strict four-layer architecture with dependencies pointing inward.

```text
Presentation  ──▶  Application  ──▶  Domain
      │                 ▲
      └──▶ Infrastructure ──┘   (Infrastructure implements abstractions declared by
                                 Application/Domain; it is never imported by them)
```

Dependency directions, in detail:

| Layer | May import | Must not import |
| --- | --- | --- |
| `domain` | `bitrex.domain.*`, Python standard library | `application`, `infrastructure`, `presentation`, FastAPI, SQLAlchemy, Pydantic, DB drivers, HTTP clients, exchange SDKs |
| `application` | `bitrex.domain.*`, `bitrex.application.*`, standard library | `infrastructure`, `presentation`, FastAPI, SQLAlchemy ORM models, concrete DB drivers |
| `infrastructure` | `bitrex.domain.*`, `bitrex.application.*` (ports, DTOs), `bitrex.infrastructure.*`, standard library, third-party libraries | `presentation` |
| `presentation` | `bitrex.application.*`, `bitrex.domain.*` (read-only for error mapping/serialization), `bitrex.presentation.*`, FastAPI | business logic; must not contain rules that belong to Domain/Application |

Additional rules:

- **Domain is pure.** No I/O, no framework imports, no ORM, no network, no clock reads other than
  through an injected `IClock`. Domain code must be testable without a database or a web server.
- **Use dependency inversion.** Application and Domain declare the interfaces they need (ports);
  Infrastructure provides implementations. Concrete infrastructure types are wired only at the
  composition root (`presentation/wiring/`).
- **Presentation is thin.** HTTP handlers parse and validate input, call one use case, and map the
  result or error to a response. No calculations, no branching on business state, no direct
  repository or ORM use.
- **No cross-layer shortcuts.** A route may not import a repository implementation, an ORM model, or
  a SQLAlchemy session.
- **No circular imports.** If you need one, the boundary is wrong.
- `presentation` importing `infrastructure` is permitted **only** in the composition root
  (`bitrex/presentation/wiring/`). Anywhere else it is a violation.

The rules above are enforced mechanically by `backend/scripts/check_architecture.py` (see
[`backend/AGENTS.md`](backend/AGENTS.md) §7). Run it before declaring backend work complete.

---

## 4. Financial correctness (non-negotiable)

Bitrex simulates leveraged crypto futures. Money bugs are the most serious class of bug in this
codebase.

1. **`Decimal` only.** All monetary and quantity arithmetic uses Python `Decimal` (or integers in
   minor units where documented). **Never** use `float` for money, price, quantity, fees, PnL,
   margin, funding, or liquidation calculations. `float` in a financial expression is a review
   blocker.
2. **No implicit float coercion.** Never `float(...)` a `Decimal`, never `Decimal(0.1)`, never mix
   `Decimal` and `float` in one expression (Python raises — do not "fix" it by casting to float).
   Construct `Decimal` from strings: `Decimal("0.1")`.
3. **Fixed precision in the database.** Monetary and quantity columns are PostgreSQL `NUMERIC`
   (with explicit precision/scale), never `REAL` or `DOUBLE PRECISION`.
4. **Explicit rounding.** Every calculation that rounds must state the rounding mode
   (`ROUND_HALF_UP`, `ROUND_DOWN`, …) and the target scale, and that choice must be documented in
   `docs/DECISIONS.md`. Rounding is a policy, not an accident. See `docs/DECISIONS.md` ADR-008.
5. **Balances are derived, never mutated.** There is no `UPDATE balances SET amount = ...`.
   Account balances are computed from an **append-only ledger**. A cached balance is a rebuildable
   projection that may be discarded and recomputed at any time.
6. **Corrections are compensating entries.** Posted ledger entries are immutable. To fix a mistake,
   append a reversing or adjusting entry with a reason and a reference to the original entry. Never
   edit or delete a posted entry.
7. **Never trust the client.** Client-supplied balances, equity, PnL, margin, leverage limits,
   position size validity, fee amounts, or authorization claims are **inputs to validate, never
   facts to store**. The backend recomputes everything from its own state.
8. **Prices come from the backend's own market data view.** A client-submitted mark price is never
   authoritative for PnL, margin, or liquidation.
9. **Document policy before implementing it.** Fee model, funding, initial/maintenance margin,
   liquidation, and precision rules must be written in `docs/DECISIONS.md` and `docs/DATABASE.md`
   before the code that implements them exists.
10. **Unrealized PnL is not collateral.** Never add unrealized PnL to the ledger balance or to
    available margin without an explicit, documented policy. Double counting collateral and
    unrealized PnL is a known, expected failure mode — see `docs/DATABASE.md` §4.6.
11. **Money crossing the API boundary is a string.** JSON numbers are IEEE-754 doubles in most
    clients; monetary values are serialized as decimal strings (see `docs/API.md` §2.6).

---

## 5. Event-driven rules

Every meaningful business state transition produces a **domain event**.

1. **Emit on transition.** Order accepted, order rejected, order filled (partially or fully), order
   cancelled, position opened/increased/reduced/closed, funds reserved/released, fee charged, funding
   applied, liquidation triggered, user blocked, feature flag changed — each is an event.
2. **Append-only `events` table.** Events are inserted, never updated or deleted. Corrections are new
   events. Enforce this in the database, not only in application code (`docs/DATABASE.md` §7).
3. **Event identity.** Every event has a stable `event_id` (generated by the producer, not the DB
   sequence), an `event_type`, an `aggregate_type` + `aggregate_id`, an optional `user_id`, and an
   `event_version` (integer schema version of the payload).
4. **Two timestamps.** `occurred_at` is when the business fact happened (from `IClock`);
   `recorded_at` is when the row was persisted (DB default). They are not interchangeable, and
   ordering by `recorded_at` is *persistence* order, not *occurrence* order. Admin UI must show both
   and label them correctly.
5. **Correlation and causation.** Every event carries `correlation_id` (one end-to-end user or system
   request) and `causation_id` (the `event_id` of the event that directly caused this one, or null).
   These are required for tracing and debugging.
6. **Idempotency.** Producers that may retry must supply a deduplication key; the store enforces
   uniqueness so a retried write cannot duplicate an event. Consumers must be idempotent by
   `event_id`.
7. **Payload is versioned.** `payload` is `JSONB` plus `event_version`. Adding fields is a compatible
   change; removing, renaming, or retyping fields requires a new version and a documented migration
   path. Readers must handle all versions they claim to support.
8. **Ordering is per-aggregate, not global.** A global sequence gives you an insertion order, not a
   causal order across aggregates. Never assume a single global order is a correct replay order for
   concurrent activity.
9. **Be honest about replay.** An append-only log is a *prerequisite* for deterministic replay, not a
   guarantee of it. Deterministic replay additionally requires: deterministic inputs (recorded market
   data, not live feeds), versioned business rules, a defined fold order, and idempotent application.
   **Do not claim the event log alone guarantees deterministic replay.** The replay design and its
   known limits are recorded in `docs/ARCHITECTURE.md` §7 and `docs/DECISIONS.md` ADR-013.

---

## 6. Feature gating, entitlements, and flags

Three **separate** concepts. Do not conflate them.

| Concept | Question it answers | Stored in |
| --- | --- | --- |
| Authentication | Who is this caller? | `users`, `sessions`/`refresh_tokens` |
| Authorization / account status | Is this caller allowed to act at all? | `users.status`, roles |
| Subscription entitlement | Which product tier is this account on? | `plans`, `subscriptions`, `plan_features` |
| Feature flag | Is this capability switched on for this environment/cohort? | `feature_flags` |

Rules:

1. **Every premium-capable use case calls the entitlement port before doing work:**
   `IEntitlementService.check(user_id, feature_key) -> EntitlementDecision`.
   This is a use-case-level call in Application, not a UI check and not a middleware afterthought.
2. **Initial policy:** the free plan grants **all currently implemented features**. The entitlement
   implementation must therefore be able to return "allowed" for everything at launch — but the
   *interface and the call sites must already exist* so that premium gating can be introduced
   without touching business logic.
3. **Entitlement is not security.** A positive entitlement decision never bypasses authentication,
   authorization, account-block checks, or risk limits. A blocked user with a paid plan is blocked.
   Evaluate account status and entitlement **independently**, and treat "blocked" as authoritative.
4. **Flags are database-backed.** Feature flags live in the `feature_flags` table, not in `if
   os.getenv(...)` branches and not as hardcoded booleans in business logic. Business code asks the
   flag port; it does not read config directly.
5. **Safe defaults.** An unknown, missing, or unreadable flag evaluates to its documented `default_value`
   — and for anything that can move money or place orders, the safe default is **off**. Flag lookup
   failure must not grant a capability.
6. **Audit flag changes.** Every flag mutation is written to `admin_actions` and emits an event,
   recording actor, old value, new value, and reason.
7. **No payment coupling in the core.** Domain and Application must not import a payment provider SDK.
   Billing is an Infrastructure concern behind a port. Billing is **not implemented** in this
   scaffold.

See `docs/ARCHITECTURE.md` §9 and `docs/DECISIONS.md` ADR-018/ADR-019.

---

## 7. Security rules

1. **The backend is the sole authority.** Authentication and authorization decisions are made by the
   backend, on every request. The frontend is a client, never a gatekeeper.
2. **Admin role enforced server-side.** Every `/api/admin/*` endpoint must enforce the admin role in
   the backend — as a FastAPI dependency that fails closed — in addition to any UI-level hiding.
   Hiding a route or a button is **not** authorization. A missing dependency is a critical bug.
3. **Fail closed.** If a token cannot be validated, a role cannot be resolved, or the permission store
   is unavailable, deny the request. Never default to allow.
4. **Validate all external input.** Every request body, query parameter, path parameter, and header
   is validated (types, ranges, enums, lengths, decimal precision). Never pass raw client input into
   SQL, a shell, a file path, or a log line unescaped.
5. **Never store plaintext passwords.** Use a memory-hard password hash (Argon2id preferred) with
   per-user salt and documented parameters. Never log, return, or email passwords.
6. **Generic auth errors.** Login failures return one generic message regardless of whether the email
   exists, the password was wrong, or the account is blocked — do not build a user-enumeration oracle.
   (Exception: an authenticated user asking about their own account may be told it is blocked.)
7. **Tokens.** Access tokens are short-lived and validated statelessly; refresh tokens are opaque,
   stored **hashed**, rotated on use, and revocable. Never put secrets in URLs, `localStorage`-only
   designs without a documented threat-model decision, or logs.
8. **Secrets stay out of the repo.** `.env` files are git-ignored; `.env.example` holds placeholders
   only. Secrets are injected at deploy time. Never commit a real key even in a test fixture.
9. **Rate limiting** must be considered and documented before authentication and order endpoints are
   implemented (`docs/SECURITY.md` §5). Unbounded login and order endpoints are not acceptable.
10. **Audit security-sensitive operations.** Admin actions, block/unblock, login failures, privilege
    changes, and flag changes are audited with actor, target, action, timestamp, outcome, and
    correlation ID — but **never** with passwords, tokens, or other secrets in the record.
11. **Redact in logs and admin views.** Passwords, tokens, cookies, `Authorization` headers, and
    secret env values are redacted before logging or display. Error payloads returned to clients must
    not leak stack traces, SQL, internal paths, or dependency versions.

See [`docs/SECURITY.md`](docs/SECURITY.md).

---

## 8. Frontend rules

1. **No business logic in the UI.** React components must not compute PnL, margin, liquidation price,
   fees, funding, position size validity, leverage limits, or balances. Those come from the backend.
   Formatting and display-only derivation (e.g. grouping rows for rendering) is fine.
2. **Documented endpoints only.** The frontend calls only endpoints documented in `docs/API.md`. No
   guessed URLs, no scraping, no direct database or ORM access, no server-side SQL.
3. **No fabricated success.** Never mock a production endpoint, never return hardcoded fake prices or
   balances as if they came from the backend, and never swallow an API error to render a happy state.
   Test doubles belong in tests and must be clearly marked as fixtures.
4. **Separate concerns.** API clients (`lib/api/`), shared types (`types/`), feature logic
   (`features/`), presentational components (`components/`), and route files (`app/`) stay separate.
   Components do not call `fetch` directly; they go through the typed client.
5. **Admin UI lives under `frontend/app/admin/`** and is presentation only — the backend enforces the
   admin role regardless of what the UI shows.
6. **UI state is never authoritative.** Client state is a cache of server state. On any conflict, the
   server wins. Never let optimistic UI become the record of a financial fact.
7. **Typed contract.** API types are derived from the documented contract (and, once it exists, from
   the generated OpenAPI schema) — not hand-written in parallel with a contradictory definition. See
   `docs/API.md` §11.
8. **Every async surface has loading, empty, and error states.** No bare spinners over a blank screen,
   no silent empty tables, no unhandled promise rejections.

See [`frontend/AGENTS.md`](frontend/AGENTS.md).

---

## 9. Definition of done for any change

A change is complete only when:

- [ ] It stays inside the agent's ownership boundary, or a shared-change proposal exists and was approved.
- [ ] It does not contradict `docs/API.md`, `docs/ARCHITECTURE.md`, `docs/DATABASE.md`, or `docs/DECISIONS.md`.
- [ ] Any new contract element is documented **first**, and marked `PROPOSED — DECISION REQUIRED` if undecided.
- [ ] Money paths use `Decimal`/`NUMERIC` and have explicit rounding.
- [ ] State transitions emit events; new event types are documented.
- [ ] Premium-capable use cases call `IEntitlementService.check(...)`.
- [ ] Tests exist for the new behavior and were actually executed.
- [ ] `backend/scripts/check_architecture.py` passes (backend changes).
- [ ] Lint, format, and type checks were run, with results reported honestly.
- [ ] No secrets, no real credentials, no fake "it works" claims.
- [ ] No unrelated files were modified, and nothing was committed or pushed without instruction.

---

## 10. Quick reference

| I need to… | Go to |
| --- | --- |
| Understand the system | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Call or add an endpoint | [`docs/API.md`](docs/API.md) |
| Touch a table | [`docs/DATABASE.md`](docs/DATABASE.md) |
| Build an admin screen | [`docs/ADMIN.md`](docs/ADMIN.md) |
| Know why something is the way it is | [`docs/DECISIONS.md`](docs/DECISIONS.md) |
| Set up or run checks | [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) |
| Handle auth, secrets, audit | [`docs/SECURITY.md`](docs/SECURITY.md) |
| Work in the backend | [`backend/AGENTS.md`](backend/AGENTS.md) |
| Work in the frontend | [`frontend/AGENTS.md`](frontend/AGENTS.md) |
