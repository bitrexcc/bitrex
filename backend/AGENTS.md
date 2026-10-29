# backend/AGENTS.md — Backend Rules (Person A)

Applies to everything under `backend/`. The root [`AGENTS.md`](../AGENTS.md) still applies in full; this
file adds backend-specific rules and does not relax any of them.

**Ownership: Person A and their agent only.** Do not modify `frontend/`, `docs/`, root configuration, or
`scripts/` from here. See root `AGENTS.md` §2 and §8.

**Status: this backend is a scaffold.** There are four empty layer packages, a `pyproject.toml`, and a
boundary checker. There is no FastAPI app, no database model, no repository, no use case. Do not describe
anything in here as working.

---

## 1. Read before writing code

1. Root [`AGENTS.md`](../AGENTS.md) — architecture, financial correctness, events, security, ownership.
2. [`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) — layers, ports, ledger, replay.
3. [`../docs/API.md`](../docs/API.md) — the contract you implement. Not a suggestion.
4. [`../docs/DATABASE.md`](../docs/DATABASE.md) — schema you persist into.
5. [`../docs/SECURITY.md`](../docs/SECURITY.md) — auth, validation, audit.
6. [`../docs/DECISIONS.md`](../docs/DECISIONS.md) — what is decided and what is not.

If a required behavior is `DECISION REQUIRED`, **stop and ask**. Do not pick a value and move on.

---

## 2. Package layout

```text
backend/
├── pyproject.toml
├── .env.example
├── migrations/                 # Alembic (no revisions yet)
│   └── versions/
├── scripts/
│   └── check_architecture.py   # import-boundary enforcement
├── tests/
│   ├── unit/
│   ├── integration/
│   └── architecture/
└── src/bitrex/
    ├── domain/
    ├── application/
    ├── infrastructure/
    └── presentation/
```

Imports are absolute and rooted at `bitrex`: `from bitrex.domain.orders import Order`. No relative
imports across layers.

---

## 3. Layer responsibilities

### 3.1 Domain — `src/bitrex/domain/`

**Reserved for:**

- **Entities** — `Order`, `Position`, `LedgerEntry`, `LedgerAccount`, `Instrument`, `User`.
- **Value objects** — `Money`, `Price`, `Quantity`, `Leverage`, `MarginRequirement`, `OrderId`.
- **Domain events** — `OrderPlaced`, `OrderFilled`, `PositionOpened`, `MarginReserved`, …
- **Domain exceptions** — `InsufficientMargin`, `InvalidQuantity`, `OrderNotCancellable`,
  `PrecisionViolation`.
- **Policies and invariants** — minimum notional, tick/step alignment, margin sufficiency, liquidation
  threshold, order state machine transitions.
- **Pure domain services** — fee calculation, PnL calculation, liquidation price, funding accrual. Pure
  functions or objects with no I/O.

**Forbidden imports:** FastAPI, SQLAlchemy, Pydantic transport models, `asyncpg`/`psycopg`, `httpx`,
exchange SDKs, `os`, `pathlib` for I/O, and anything that reads the clock (`datetime.now()`,
`utcnow()`). Time comes from an injected `IClock`.

**Testability requirement:** every domain rule must be testable with no database, no network, and no
fixture beyond plain objects.

### 3.2 Application — `src/bitrex/application/`

**Reserved for:**

- **Use cases** — one per business action: `PlaceOrder`, `CancelOrder`, `ClosePosition`,
  `GetAccountBalance`, `RegisterUser`, `BlockUser`.
- **Commands and queries** — explicit input DTOs, one per use case.
- **Ports/interfaces** — the abstractions the use case needs (`IOrderRepository`, `IEventStore`,
  `IMarketDataProvider`, `IEntitlementService`, `IUnitOfWork`, `IClock`, …). Declared here, implemented
  in Infrastructure.
- **DTOs** where a result shape differs from a domain entity.
- **Transaction and orchestration boundaries** — the use case owns the unit of work.

**Forbidden imports:** `infrastructure`, `presentation`, FastAPI, SQLAlchemy ORM models, DB drivers,
HTTP clients.

**Every use case does this, in this order:**

```text
1. Authorize (the caller's identity arrives already authenticated from Presentation)
2. Check entitlement: IEntitlementService.check(user_id, feature_key)   -- if the action is premium-capable
3. Check account status (blocked ⇒ reject)
4. Load aggregates through ports
5. Invoke domain logic (invariants live in Domain)
6. Persist through ports, inside one unit of work
7. Append domain events to IEventStore, in the same transaction
8. Return a result DTO
```

A use case that skips step 2 for a premium-capable action is a review blocker.

### 3.3 Infrastructure — `src/bitrex/infrastructure/`

**Reserved for:**

- **Database implementation and persistence mappings** — SQLAlchemy models, mappers, session handling.
- **Repository implementations** — `PostgresOrderRepository`, `PostgresLedgerRepository`, …
- **Market data adapters** — the simulated provider; later a real feed.
- **Authentication adapters** — password hashing, token issuing/validation, session storage.
- **Entitlement adapters** — reads `plans`/`subscriptions`/`plan_features`.
- **Event persistence and replay support** — `PostgresEventStore`, snapshot/rebuild helpers.
- **External integrations** — none today.

**Forbidden imports:** `presentation`.

**Rules:**

- An adapter translates; it does not decide. No business branching in a repository.
- No ORM model may leak into a port signature. Map to domain objects at the boundary.
- **No fake adapters.** A `PostgresOrderRepository` that returns `[]` is worse than no class: it makes an
  unimplemented path look integrated. If it is not implemented, it does not exist.
- Every port needs at least one test implementation (deterministic fake) in `tests/`, plus a real one
  here — with a shared contract test where practical.

### 3.4 Presentation — `src/bitrex/presentation/`

**Reserved for:**

- **FastAPI application setup** — app factory, middleware, exception handlers, lifespan.
- **API routes** — one router per resource group, mounted under `/api/`.
- **Request and response schemas** — Pydantic models that mirror `docs/API.md` exactly.
- **Authentication and authorization dependencies** — `get_current_user`, `require_admin`.
- **Error-to-HTTP mapping** — domain/application exception → status code + error code from
  `docs/API.md` §3.2.
- **Dependency injection wiring** — the composition root.

**Forbidden:** business logic. No calculations, no state machines, no repository access, no ORM use.

**Composition root rule:** `presentation` may import `infrastructure` **only** inside
`presentation/wiring/`. Everywhere else it is a violation, and the checker enforces it.

A handler should read as: validate → call one use case → map result/error → return.

---

## 4. Dependency matrix (enforced)

| ↓ imports → | Domain | Application | Infrastructure | Presentation | stdlib | 3rd-party |
| --- | --- | --- | --- | --- | --- | --- |
| **Domain** | ✔ | ✘ | ✘ | ✘ | ✔ | ✘ |
| **Application** | ✔ | ✔ | ✘ | ✘ | ✔ | ✘ |
| **Infrastructure** | ✔ | ✔ | ✔ | ✘ | ✔ | ✔ |
| **Presentation** | ✔ | ✔ | △ (wiring only) | ✔ | ✔ | ✔ |

Enforcement: `python scripts/check_architecture.py` (from `backend/`). Run it before declaring any backend
task complete. It fails on real violations — it is not a placeholder.

**Do not add exceptions to the checker to make your code pass.** If the checker is wrong, the layer
design is wrong; propose a change to `docs/ARCHITECTURE.md` §3.2 instead.

---

## 5. Ports and adapters

Every external dependency is behind a port declared by the layer that needs it.

Required for each port:

1. **Explicit contract** — purpose, signatures, input/output types, error semantics, transactional
   behavior, idempotency.
2. **Two implementations** — a deterministic fake for tests and a real one in `infrastructure/`.
3. **Contract tests** — one suite parameterized over both, so the fake cannot drift.
4. **Documented failure behavior** — errors, timeouts, retries, idempotency keys.

Ports planned (none implemented): `IMarketDataProvider`, `IUserRepository`, `IOrderRepository`,
`IPositionRepository`, `ILedgerRepository`, `IEventStore`, `IAuthProvider`, `IEntitlementService`,
`IFeatureFlagRepository`, `IClock`, `IUnitOfWork`, `IOrderMatchingEngine`. Details:
`docs/ARCHITECTURE.md` §4.2.

**A port with one implementation is untested abstraction.** If you add a port, add its fake and its
contract test in the same change.

---

## 6. Financial and event rules (backend specifics)

- `Decimal` for every monetary/quantity value. `float` anywhere in a money path is a blocker. No
  `float()`, no `Decimal(0.1)` (use `Decimal("0.1")`), no mixing.
- Rounding is explicit and policy-driven: `docs/DECISIONS.md` ADR-008. Quantities round **down**;
  never grant a user more size than requested.
- **Never `UPDATE` a balance.** Append ledger entries; derive balances. No `users.balance` column, ever.
- Posted ledger entries are immutable. Corrections are compensating entries with `reverses_entry_id`.
- Every state transition appends an event in the **same transaction** as the state change.
- `occurred_at` comes from `IClock`; `recorded_at` from the database. Do not swap them.
- Events carry `correlation_id` and `causation_id`. Thread the correlation ID from the HTTP boundary.
- Do not claim the event log guarantees deterministic replay. It does not (`docs/ARCHITECTURE.md` §5.5).

---

## 7. Automated checks

```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
uv run python scripts/check_architecture.py
```

| Check | What it actually verifies |
| --- | --- |
| `check_architecture.py` | Parses every module with `ast`, derives its layer from the path, validates each import against §4, forbids framework imports in `domain`/`application`, and restricts `presentation → infrastructure` to `presentation/wiring/` |
| `ruff` | Style, imports, bugbear, async correctness, bandit-style security rules |
| `mypy --strict` | Types on `src/bitrex` |
| `pytest` | Behavior. Currently collects **0 tests** — that is the honest state, not a success |

**Never report a check as passing unless you ran it and saw it pass.** If a check cannot run (missing
`uv`, missing dependency), say so.

### Planned checker extensions (not implemented yet)

Recorded so they are added deliberately, not improvised:

- AST scan forbidding `float` literals/calls in money-handling modules.
- AST scan forbidding `datetime.now()`/`utcnow()` outside `infrastructure/clock.py`.
- AST scan forbidding direct DB driver imports outside `infrastructure/persistence/`.

---

## 8. Tests

| Directory | Contents | Requirements |
| --- | --- | --- |
| `tests/unit/` | Domain invariants, value objects, pure services, use cases with fakes | No I/O, fast, deterministic |
| `tests/integration/` | Repositories, ledger, event store, constraints, concurrency | Real PostgreSQL (`@pytest.mark.integration`); never SQLite |
| `tests/architecture/` | Boundary checks as tests | Thin wrapper over the checker logic |

Required coverage before financial features ship: ledger immutability (assert the DB rejects
`UPDATE`/`DELETE`), balance equals ledger fold, compensating entries restore a corrected balance,
concurrent appends cannot lose an update, `Decimal` precision and rounding boundaries, event idempotency,
admin route `403`/`401` matrix, liquidation threshold boundaries.

Forbidden: tests that assert nothing, tests that only assert a mock was called, skipped tests left
behind, snapshot tests over financial values without asserting the numbers.

---

## 9. Migrations

- Alembic. `migrations/versions/` is empty — no revisions exist.
- **Do not generate the whole proposed schema as one migration.** One migration per feature, when that
  feature is implemented.
- Review autogenerate output by hand: constraint names, check constraints, partial indexes, and triggers
  are not reliably generated.
- Seeds (roles, free plan, default flags) are separate idempotent data migrations.
- Never edit an applied migration. Never `downgrade base` on a real database.

---

## 10. Backend definition of done

- [ ] Contract implemented exactly as `docs/API.md` describes — no invented fields, no extra endpoints.
- [ ] Correct layer for every file; `check_architecture.py` passes.
- [ ] Money paths use `Decimal`/`NUMERIC` with explicit rounding.
- [ ] State transitions emit documented events, in the same transaction.
- [ ] Premium-capable use cases call `IEntitlementService.check()`.
- [ ] Admin routes enforce the admin role as a dependency and have `401`/`403` tests.
- [ ] Tests written and actually executed; output reported honestly.
- [ ] `ruff`, `mypy`, `pytest` results reported (including failures).
- [ ] No secrets, no real credentials, no `.env` committed.
- [ ] Nothing committed or pushed without explicit instruction.
- [ ] No files outside `backend/` modified (or a proposal exists and was approved).
