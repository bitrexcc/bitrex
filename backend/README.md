# Backend (`backend/`)

Owned by **Person A**. Only Person A's agent may modify files in this directory. See
[`../AGENTS.md`](../AGENTS.md) and [`AGENTS.md`](AGENTS.md).

Bitrex backend: FastAPI + Pydantic + SQLAlchemy 2 + Alembic + PostgreSQL, organised as a strict
four-layer architecture with application-owned ports and infrastructure adapters.

## Status: scaffold only

There is **no application code**. No FastAPI app, routes, use cases, domain models, repositories,
adapters, or migrations exist. Package `__init__.py` files carry docstrings that state the layer
contract; nothing executes.

What exists and is meaningful today:

| Item | Purpose |
| --- | --- |
| `pyproject.toml` | Declared stack, tool configuration (Ruff, mypy, pytest), dependency groups |
| `.env.example` | Documented environment variable names with placeholder values |
| `src/bitrex/{domain,application,infrastructure,presentation}/` | Layer packages whose dependency rules are enforced by a checker |
| `tools/check_architecture.py` | Stdlib-only import-boundary enforcer (see `../docs/ARCHITECTURE.md` §3) |
| `tests/test_architecture_rules.py` | Proves the checker catches real violations |
| `migrations/` | Empty by design; see its README |

## Architecture (one paragraph)

`presentation` handles HTTP and maps it to commands/queries; `application` orchestrates use cases,
owns the ports and the transaction boundary; `domain` holds entities, value objects, policies, events
and financial arithmetic with no I/O; `infrastructure` implements the ports (database, market data,
auth, entitlements, event store). Dependencies point inwards only, and the one exception —
presentation constructing adapters — is confined to `bitrex.presentation.composition`.

## Setup

```bash
cd backend
uv sync
cp .env.example .env
```

## Commands

Working today:

```bash
uv run python -m tools.check_architecture   # layer boundaries + forbidden imports
uv run ruff check .
uv run ruff format --check .
uv run mypy src tools tests
uv run pytest
```

Not working yet (no implementation to run):

```bash
uv run uvicorn bitrex.presentation.app:app --reload   # no app factory
uv run alembic upgrade head                           # no migrations
```

Do not add stubs to make these "work". They become valid when the first real feature lands.

## Rules that matter most here

- Money is `Decimal`; never `float`. Persistence uses `NUMERIC`. Rounding policy must be decided
  before financial code is written (`../docs/DECISIONS.md`).
- Balances are derived from the append-only ledger; there is no balance column to update.
- Every state transition emits a persisted domain event in the same transaction.
- External dependencies are behind ports with at least a deterministic and a real implementation.
  Never ship a placeholder adapter that pretends to work.
- Every `/api/admin/*` route enforces the admin role server-side.
- `docs/API.md` is the contract. Do not invent endpoints, fields, error codes, env vars, or columns.

## Current limitations

- No HTTP server, database connection, repository, or migration.
- No test exercises product behaviour, because there is no product behaviour.
- No CI workflow is included; run the commands above locally/in review.
- Market-data provider, auth strategy, position/margin model, fees, funding and liquidation are
  undecided; see [`../docs/DECISIONS.md`](../docs/DECISIONS.md).

## Documentation

- [`../docs/API.md`](../docs/API.md) — contract
- [`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) — layers, ports, events, ledger, replay
- [`../docs/DATABASE.md`](../docs/DATABASE.md) — proposed schema
- [`../docs/SECURITY.md`](../docs/SECURITY.md) — auth, authorization, audit
- [`../docs/DEVELOPMENT.md`](../docs/DEVELOPMENT.md) — workflow and commands
