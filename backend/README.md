# Backend (`backend/`)

Owned by **Person A**. Only Person A's agent may modify files in this directory. See
[`../AGENTS.md`](../AGENTS.md) and [`AGENTS.md`](AGENTS.md).

Bitrex backend: FastAPI + Pydantic + SQLAlchemy 2 + Alembic + PostgreSQL, organised as a strict
four-layer architecture with application-owned ports and infrastructure adapters. It implements the
paper-trading simulator described in [`../docs/API.md`](../docs/API.md): virtual balances backed by an
append-only double-entry ledger, one-way isolated-margin perpetual positions, market/limit/stop/take-
profit orders, liquidation, entitlements and administration.

**Paper trading only.** No real money, no exchange orders, no custody. Binance market data is read-only
and public; it cannot move funds.

## What is implemented

| Area | Status |
| --- | --- |
| Domain | `Decimal` money arithmetic, orders + state machine, positions/PnL/margin/liquidation, fills, ledger double-entry types, events, entitlement keys, errors |
| Application | Use cases for auth, accounts, market, trading (place/cancel/close/trigger/liquidate), plans, entitlements, admin, idempotency, error recording |
| Infrastructure | SQLAlchemy models + repositories, unit of work, append-only event store, Alembic migration with DB triggers, Argon2id, JWT + rotating refresh tokens, in-memory rate limiter, simulation/Binance/unavailable market data, DB-backed entitlements |
| Presentation | FastAPI app factory, middleware (request id, security headers, CORS), single error envelope, all 34 documented routes, wiring in `presentation/composition.py` |
| Tests | Domain unit tests; PostgreSQL integration tests for auth, account/ledger, trading, admin/audit; architecture-boundary tests |
| Tooling | `bitrex` operator CLI (`grant-admin`, `audit-ledger`) |

Not implemented (and intentionally not faked): funding payments, multi-asset/margin modes beyond
isolated, partial position close via API, billing/payment processing, real order routing.

## Architecture (one paragraph)

`presentation` handles HTTP and maps it to commands/queries; `application` orchestrates use cases, owns
the ports and the transaction boundary; `domain` holds entities, value objects, policies, events and
financial arithmetic with no I/O; `infrastructure` implements the ports (database, market data, auth,
entitlements, event store). Dependencies point inwards only, and the one exception — presentation
constructing adapters — is confined to `bitrex.presentation.composition`.

## Setup

```bash
cd backend
uv sync
cp .env.example .env          # then set a real BITREX_JWT_SECRET / IP hash secret
uv run alembic upgrade head   # creates the schema and seeds roles, plans, flags, instruments
```

The migration seeds reference data (roles, `FREE` plan, feature flags, three instruments). It does not
create users; register through `POST /api/auth/register`, then grant the admin role:

```bash
uv run bitrex grant-admin --email admin@example.com
uv run bitrex audit-ledger          # verifies balance + projection integrity
```

## Run

```bash
uv run uvicorn bitrex.presentation.app:app --reload --port 8000
```

`BITREX_MARKET_DATA_PROVIDER` defaults to `simulation` in the template so the app is usable locally
without network access; production must run `none` or `binance` deliberately. The background loop
(`BITREX_TRADING_LOOP_INTERVAL_SECONDS`) evaluates triggers, resting limit orders and liquidations;
`0` disables it, which is how tests drive `process_market_tick` deterministically.

## Checks

```bash
uv run python -m tools.check_architecture   # layer boundaries + forbidden imports
uv run ruff check .
uv run ruff format --check .
uv run mypy src tools tests
uv run pytest
```

Integration tests need a disposable PostgreSQL database with the migration applied — the fixture drops
and recreates the `public` schema itself:

```bash
export BITREX_TEST_DATABASE_URL=postgresql+psycopg://bitrex:CHANGE_ME_LOCAL_ONLY@localhost:5432/bitrex_test
uv run pytest
```

## Rules that matter most here

- Money is `Decimal`; never `float`. Persistence uses `NUMERIC`. Rounding policy lives in
  `domain/money.py` and is documented in `change-requests/2026-10-31-financial-policies.md`.
- Balances are derived from the append-only ledger; `ledger_balances` is a projection that a database
  trigger keeps honest, and `bitrex audit-ledger` re-verifies it.
- Every state transition emits a persisted domain event in the same transaction. Replay is
  event-sourced per aggregate version; global ordering and external inputs are recorded, not assumed.
- Every `/api/admin/*` route enforces the admin role server-side, and mutations (including refusals)
  write an `admin_actions` audit row.
- `docs/API.md` is the contract. Do not invent endpoints, fields, error codes, env vars, or columns.

## Contract notes and open decisions

- Financial defaults that the contract does not pin down numerically (fees, slippage, liquidation
  penalty, settlement asset, initial grant) are recorded as **PROPOSED — DECISION REQUIRED** in
  [`change-requests/2026-10-31-financial-policies.md`](change-requests/2026-10-31-financial-policies.md).
- The operator CLI is local tooling; it adds no HTTP surface.
- Known limitations: rate limiting is per-process and in-memory; funding is not modelled; the event
  stream supports deterministic replay only for the guarantees listed in that change request;
  the Binance adapter is untested against the live API in CI (no network in tests).

## Documentation

- [`../docs/API.md`](../docs/API.md) — contract
- [`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) — layers, ports, events, ledger, replay
- [`../docs/DATABASE.md`](../docs/DATABASE.md) — schema
- [`../docs/SECURITY.md`](../docs/SECURITY.md) — auth, authorization, audit
- [`../docs/DEVELOPMENT.md`](../docs/DEVELOPMENT.md) — workflow and commands
