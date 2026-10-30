# Bitrex

Bitrex is a **crypto futures paper-trading simulator**: a learning and prototyping environment where
users trade perpetual-futures-style contracts against **virtual balances**.

> **Not a real exchange.** Bitrex does not touch real money, does not place real orders, does not
> custody funds, and must never be presented as an investment service or broker. Every balance in the
> system is simulated.

> **Status: repository foundation only.** No application features are implemented. There is no
> authentication, no trading engine, no order execution, no position management, no liquidation, no
> market data integration, no admin backend, and no user interface. Everything below describes the
> **intended** system, defined by the documents in [`docs/`](docs/).

---

## Planned capabilities

| Area | Intended capability | Status |
| --- | --- | --- |
| Accounts | Registration, login, session refresh, profile | Not implemented |
| Virtual funds | Initial virtual balance, ledger-derived balances, margin reservation | Not implemented |
| Market data | Instrument catalogue, current prices, market status | Not implemented (no provider chosen) |
| Trading | Market/limit orders, cancels, fills, positions, close position | Not implemented |
| Risk | Leverage limits, margin checks, simulated liquidation | Not implemented (policies undecided) |
| History | Orders, trades, positions, ledger history | Not implemented |
| Events | Append-only domain event log with admin inspection | Not implemented |
| Subscriptions | Plans, entitlements, database-backed feature flags | Not implemented (interface designed) |
| Admin | Users, events, trading oversight, system health, flags | Not implemented (specified) |

## Repository structure

```text
bitrex/
├── AGENTS.md                 # Rules every agent must follow (ownership, architecture, safety)
├── README.md                 # This file
├── docs/                     # Shared, authoritative documentation (maintained centrally)
│   ├── API.md                # Proposed REST/JSON API contract
│   ├── ADMIN.md              # Admin panel specification and its API dependencies
│   ├── ARCHITECTURE.md       # Layers, ports, events, ledger, replay, testing strategy
│   ├── DATABASE.md           # Proposed PostgreSQL schema
│   ├── DEVELOPMENT.md        # Setup, tooling, commands, workflow
│   ├── SECURITY.md           # AuthN/AuthZ, secrets, audit, redaction
│   └── DECISIONS.md          # Architecture decision register
├── backend/                  # Person A's workspace (Python)
└── frontend/                 # Person B's workspace (Next.js)
```

## Architecture at a glance

- **Backend**: Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL, tested with
  pytest, linted with Ruff, type-checked with mypy — in a strict four-layer architecture
  (`domain` → `application` → `infrastructure`/`presentation`), with dependencies pointing inwards.
- **Accounting**: an append-only double-entry ledger is the source of truth; balances are rebuildable
  projections; corrections are compensating entries. Monetary values are `Decimal` in Python and
  `NUMERIC` in PostgreSQL — never floating point.
- **Events**: every meaningful state transition emits a persisted domain event with identity,
  ordering, versioning and correlation metadata. Replay is designed explicitly, and its limits are
  documented rather than assumed.
- **Ports and adapters**: every external dependency (database, market data, clock, entitlements,
  auth, event store) sits behind an application-owned interface with a deterministic test
  implementation and a real implementation.
- **Frontend**: Next.js App Router, React, TypeScript strict, ESLint and Prettier. Presentation only —
  no trading, risk, balance or PnL logic, and no fabricated data.
- **Contracts first**: `docs/API.md` is authoritative. Neither side invents endpoints, fields, error
  codes or semantics; changes are proposed and coordinated before implementation.

## Two-person workflow

Two developers work in parallel with separate AI agents:

- **Person A** owns `backend/` exclusively.
- **Person B** owns `frontend/` exclusively.
- Root configuration, `docs/`, and the shared contracts are **not** editable by either implementer.
  Shared changes go through a written change request in the requester's workspace
  (`backend/change-requests/` or `frontend/change-requests/`) and are integrated into `docs/API.md`
  by the maintainer **before** either side implements them.

Each integration point is protected by this rule set rather than by trust: contract changes flow
through documentation, not through code review archaeology.

## Prerequisites

- Python **3.12+** and [`uv`](https://docs.astral.sh/uv/)
- Node.js **20+** (LTS) with `npm`
- PostgreSQL **16+** (only needed once persistence work starts)
- Git

No database, queue, cache, payment provider or exchange SDK is required at this stage, and none is
installed.

## Working with the repository today

Foundation-stage commands that are meaningful now (details and exact expectations in
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md)):

```bash
# Backend: install declared toolchain, then run the layer-boundary check
cd backend && uv sync && uv run python -m tools.check_architecture

# Frontend: install declared dependencies, then type-check and lint the scaffold
cd frontend && npm ci && npx tsc --noEmit && npx eslint .
```

These verify the scaffold's own configuration and architecture rules. They do **not** run an
application, because there is no application yet. `uv run pytest`, a backend server, and a Next.js
build have no implemented target to exercise at this stage; `docs/DEVELOPMENT.md` states precisely
what each future command will require.

## Documentation

| Document | Read it for |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Ownership rules, architecture constraints, financial-correctness and security rules |
| [`docs/API.md`](docs/API.md) | The API contract: endpoints, schemas, errors, pagination, idempotency |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Layers, dependency rules, ports, events, ledger, replay, testing |
| [`docs/DATABASE.md`](docs/DATABASE.md) | Proposed schema: tables, keys, indexes, immutability |
| [`docs/ADMIN.md`](docs/ADMIN.md) | Admin screens and the endpoints they depend on |
| [`docs/SECURITY.md`](docs/SECURITY.md) | AuthN/AuthZ boundaries, secrets, audit, redaction |
| [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) | Setup, commands, migrations, branch and PR workflow |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Accepted decisions and everything still requiring human approval |

## License

MIT — see [`LICENSE`](LICENSE).
