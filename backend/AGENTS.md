# backend/AGENTS.md — backend workspace rules

**Owner: Person A.** Only Person A's agent may create, modify, or delete files under `backend/`.

Read first: [`../AGENTS.md`](../AGENTS.md), [`../docs/API.md`](../docs/API.md),
[`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md), then [`../docs/DATABASE.md`](../docs/DATABASE.md)
and [`../docs/SECURITY.md`](../docs/SECURITY.md) for the area you are touching.

You may **read** `frontend/`, root files, and `docs/`, but you may not write to them. Shared changes
follow the protocol in `../AGENTS.md` §3 and are requested through `change-requests/` here.

---

## 1. Layer contract

| Layer | Package | May import |
| --- | --- | --- |
| Domain | `bitrex.domain` | `bitrex.domain.*`, Python standard library (`typing_extensions` allowed) |
| Application | `bitrex.application` | `bitrex.domain.*`, `bitrex.application.*`, stdlib, Pydantic for DTO validation |
| Infrastructure | `bitrex.infrastructure` | `bitrex.domain.*`, `bitrex.application.*`, `bitrex.infrastructure.*`, third-party clients |
| Presentation | `bitrex.presentation` | `bitrex.domain.*`, `bitrex.application.*`, `bitrex.presentation.*`; `bitrex.infrastructure.*` **only** under `bitrex.presentation.composition` |

### Domain (`src/bitrex/domain/`)

Belongs: entities, value objects (money, quantity, price, leverage), domain events and their
definitions, domain exceptions, invariants and policies, pure domain services, state machines.

Does not belong: FastAPI, Starlette, SQLAlchemy, Alembic, DB drivers, HTTP clients, Pydantic models,
ORM mappings, JSON serialisation of transport payloads, logging configuration, environment access,
`datetime.now()`/`uuid4()` inside pure logic (inject `IClock`/id factories instead).

Domain logic must be testable without a database, network, or application context.

### Application (`src/bitrex/application/`)

Belongs: use cases (one module per use case), commands and queries, **ports** (interfaces),
application DTOs, orchestration, authorization/entitlement gate calls, transaction boundaries via
`IUnitOfWork`, event dispatch to `IEventStore`.

Does not belong: HTTP request/response objects, status codes, SQL, ORM sessions, framework
dependencies, direct instantiation of infrastructure adapters.

### Infrastructure (`src/bitrex/infrastructure/`)

Belongs: SQLAlchemy models and mappings, repository implementations, unit of work, ledger and event
store implementations, market-data adapters, password hashing and token services, entitlement and
feature-flag implementations, external API clients, redaction utilities for logs.

Does not belong: business rules that belong to domain, HTTP routes, request validation schemas,
decisions about entitlements (only their data access).

### Presentation (`src/bitrex/presentation/`)

Belongs: FastAPI app factory, routers, request/response schemas, authentication/authorization
dependencies, exception→error-code/HTTP mapping, dependency injection wiring in `composition.py`.

Does not belong: business logic, financial arithmetic, SQL, direct repository use outside the
composition root, `try/except` blocks that convert unexpected failures into `200`.

**Rule of thumb:** if a route function contains an `if` about business state, the logic belongs in
application/domain.

---

## 2. Non-negotiable technical rules

### Money and accounting

- `Decimal` only. `float` is forbidden for amounts, prices, quantities, fees, funding, margin, PnL,
  liquidation, and rates — including in tests and fixtures.
- Persist with `NUMERIC`. Never `REAL`/`DOUBLE PRECISION`.
- Parse decimal strings; never `Decimal(float_value)` from user input.
- Every computation states its rounding point and mode; do not rely on Python's default
  `ROUND_HALF_EVEN` implicitly. The policy must be documented and decided (ADR-0007, ADR-0013).
- Balances are never written directly. Append ledger entries; the balance projection is derived.
  Corrections are compensating entries, never updates or deletes.
- Unrealized PnL never enters the ledger. Equity is computed once, from collateral + reserved margin
  + unrealized PnL.
- Never trust client input for money, margin, leverage limits, fees, prices, or authorization.
- If the financial rule is not decided, stop. Do not pick a default in code.

### Events

- Emit a domain event for every meaningful state transition, in the same transaction as the write.
- Include `eventId`, `eventType`, `schemaVersion`, `aggregateType`, `aggregateId`,
  `aggregateVersion`, `occurredAt`, `recordedAt`, `correlationId`, `causationId`, optional `userId`
  and idempotency key.
- Serialise money in payloads as decimal strings.
- Consumers must be idempotent; assume at-least-once delivery.
- Do not claim deterministic replay as a free property of the event table (ADR-0017).

### Entitlements, flags, security

- Premium-capable use cases call `IEntitlementService.check(userId, featureKey)` **before** execution.
- Entitlement ≠ authentication ≠ authorization ≠ account status ≠ risk. Never merge them.
- Feature flags are database rows read through `IFeatureFlagRepository`; no hardcoded product
  decisions and no env-var toggles for product behaviour.
- Every `/api/admin/*` route enforces the admin role via a shared dependency. Include a negative test
  for every admin endpoint.
- Generic authentication errors; no user enumeration in login; never log passwords or tokens.
- Validate all input at the boundary and all invariants in domain.

---

## 3. Ports

Every external dependency goes behind a port in `application/ports/` (or a domain abstraction for
`IClock`/id generation). Each port needs:

- an explicit interface with a documented contract (inputs, outputs, errors, side effects);
- a deterministic in-memory/test implementation and a real implementation (the real one may be
  deferred, but must not exist as a fake that claims success);
- contract tests both implementations satisfy, where practical;
- explicit timeout/retry/idempotency semantics if remote;
- documented transaction behaviour (flush/commit participation).

Planned ports: `IMarketDataProvider`, `IUserRepository`, `IOrderRepository`, `IPositionRepository`,
`ILedgerRepository`, `IEventStore`, `IAuthProvider`, `IEntitlementService`, `IFeatureFlagRepository`,
`IClock`, `IUnitOfWork`. Add others only with a documented need.

---

## 4. Testing

- Domain: invariants, precision, rounding, state transitions, property-based tests where useful.
- Application: use cases with fake ports; assert outcomes **and** emitted events; assert entitlement
  and authorization gates are enforced.
- Ports: one contract suite per port, run against deterministic and real implementations.
- API: request/response validation, status codes, error envelope, pagination, idempotency,
  authorization (admin negative tests are mandatory).
- Ledger: zero-sum per transaction, immutability, projection rebuild equality.
- Events: same-transaction write, aggregate version monotonicity, duplicate delivery tolerance.
- PostgreSQL for persistence tests (not SQLite), because the schema depends on `NUMERIC`, `JSONB`,
  `TIMESTAMPTZ`, and triggers.
- Tests must assert real behaviour. No placeholders to make CI green.

Current tests: `tests/test_architecture_rules.py` only — it proves the boundary checker works. There
is no product code to test yet.

---

## 5. Commands (working today)

```bash
uv sync
uv run python -m tools.check_architecture
uv run ruff check .
uv run ruff format --check .
uv run mypy src tools tests
uv run pytest
```

Report exactly what you ran and what happened. Do not claim `uvicorn` or `alembic` success — there is
no app and no migration yet.

---

## 6. Working with the frontend owner

- `docs/API.md` defines the contract; implementation must match it field for field, code for code.
- Need a new field, endpoint, error code, or semantic change? Write
  `change-requests/YYYY-MM-DD-<slug>.md` (see its README), get agreement, and let the maintainer update
  `docs/API.md` **before** implementing.
- Do not change response shapes "to make the frontend simpler". Do not add fields the contract does
  not define.
- Keep error codes stable; the frontend branches on them.
- Never modify `frontend/`, `docs/`, or root configuration.

---

## 7. Definition of done for a backend change

1. Matches `docs/API.md` exactly (paths, fields, status codes, error codes, pagination).
2. Layer boundaries hold (`check_architecture` passes).
3. Money is `Decimal` end to end; no float; rounding policy explicit and documented.
4. Events emitted and persisted transactionally; idempotency handled.
5. Authorization and entitlement checks present and tested (including denial paths).
6. Tests added and actually run; output reported.
7. No secrets; no invented config; no undocumented behaviour.
8. Any open decision recorded as `PROPOSED — DECISION REQUIRED` rather than guessed.
