# Bitrex

**A crypto futures paper trading simulator.** Bitrex lets people trade perpetual-style crypto futures
against a simulated matching engine, using virtual balances, with no real money and no real orders
leaving the system.

> ### Status: foundation only — the application is not implemented
>
> This repository currently contains **architecture, contracts, documentation, and empty scaffolding**.
> There is no working login, no trading engine, no order matching, no ledger implementation, and no
> market data feed. `backend/src` and `frontend/app` contain structure, not features. Anything you see
> described in the docs is a *specification*, not a shipped capability.

---

## What Bitrex is

- A **simulator**. Balances are virtual. Orders are simulated. No exchange account, no deposit, no
  withdrawal, no custody, no real settlement.
- A **leveraged futures environment**: instruments with contract specs, long/short positions, leverage,
  margin, fees, funding, and liquidation mechanics — all simulated against a virtual ledger.
- **Not a real-money exchange.** It is not a broker, not an exchange, and not a custodian. Nothing in
  this system moves real funds.

## Planned capabilities

These are planned. None are implemented yet.

| Area | Planned capability |
| --- | --- |
| Accounts | Email/password registration, login, session refresh, account status |
| Virtual funds | Append-only double-entry ledger; balances derived, never mutated |
| Markets | Instrument catalogue, prices, mark price, market status |
| Trading | Market/limit orders, cancellation, positions, close-position, fills |
| Risk | Leverage, isolated/cross margin, maintenance margin, simulated liquidation |
| Fees & funding | Configurable fee model, simulated funding payments |
| Subscriptions | Plans, entitlements, database-backed feature flags |
| Admin | User management, event feed, cross-user order/position views, system health |
| Audit | Every state transition persisted as an immutable event |

---

## Repository structure

```text
bitrex/
├── AGENTS.md              # Binding rules for all agents (read this first)
├── README.md
├── docs/                  # Shared, authoritative documentation
│   ├── API.md             # The API contract (source of truth for both sides)
│   ├── ADMIN.md           # Admin panel specification
│   ├── ARCHITECTURE.md    # Layers, ports, events, ledger, replay
│   ├── DATABASE.md        # Proposed PostgreSQL schema
│   ├── DECISIONS.md       # Architecture decision register
│   ├── DEVELOPMENT.md     # Setup, commands, workflow
│   └── SECURITY.md        # Auth, secrets, audit, redaction
├── backend/               # Person A — Python / FastAPI
│   ├── AGENTS.md
│   ├── src/bitrex/{domain,application,infrastructure,presentation}
│   ├── migrations/        # Alembic (no revisions yet)
│   ├── tests/
│   └── scripts/           # Architecture boundary checker
├── frontend/              # Person B — Next.js / TypeScript
│   ├── AGENTS.md
│   ├── app/{admin,(auth),(dashboard)}
│   ├── components/ features/ lib/ types/ tests/
├── scripts/               # Shared repository tooling (docs consistency check)
└── .github/workflows/     # CI: scaffold-appropriate checks only
```

## Architecture overview

The backend is a strict four-layer application:

```text
Presentation  ──▶  Application  ──▶  Domain
      └────────▶  Infrastructure ──┘
```

- **Domain** — entities, value objects, invariants, domain events, policies. Pure Python, no frameworks.
- **Application** — use cases, commands/queries, ports (interfaces), transaction boundaries.
- **Infrastructure** — PostgreSQL repositories, market data adapters, auth and entitlement adapters.
- **Presentation** — FastAPI app, routes, request/response schemas, error mapping, DI wiring.

Cross-cutting invariants:

- Money is `Decimal` in Python and `NUMERIC` in PostgreSQL. **Never** floating point.
- Balances are derived from an **append-only ledger**; corrections are compensating entries.
- Every business state transition produces an **immutable event** in an `events` table.
- External systems are reached only through **ports** with explicit error/timeout/idempotency contracts.
- The **backend** is the sole authority for authentication, authorization, and every financial number.

Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## How the two-person workflow operates

Two developers work in parallel, each with their own AI agent:

| Person | Owns | Stack |
| --- | --- | --- |
| **Person A** | `backend/` | Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL, pytest, Ruff, mypy |
| **Person B** | `frontend/` | Next.js (App Router), React, TypeScript strict, ESLint, Prettier |

- Each agent may only modify files inside its own directory. Neither may touch the other's code, the
  shared docs, or the root configuration without coordination.
- `docs/API.md` is the contract both sides implement against. **The contract is written before the
  code.** A shared contract change is proposed in writing and approved by a human before either side
  codes against it.
- Root-level files (`AGENTS.md`, `docs/`, `scripts/`, config) are shared and maintained separately.
- Full rules: [`AGENTS.md`](AGENTS.md) §2 and §8.

## Setup prerequisites

| Tool | Version | Needed for |
| --- | --- | --- |
| Python | 3.12+ | backend |
| [uv](https://docs.astral.sh/uv/) | latest | backend dependency management |
| Node.js | 20+ | frontend |
| npm | 10+ | frontend dependency management |
| PostgreSQL | 16+ | database (not required until migrations exist) |
| Git | 2.40+ | version control |

## Quick start (what actually works today)

Only the repository checks run against the current scaffold:

```bash
# Architecture boundary check (backend layers)
python backend/scripts/check_architecture.py

# Documentation consistency check (endpoints, links, cross-references)
python scripts/check_docs.py
```

The application itself **cannot be run yet**. `uv sync` and `npm install` will install declared
dependencies, but there is no server to start and no page to render. See
[`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) §9 for the honest command status table.

## Documentation

| Document | Contents |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Binding engineering rules and ownership matrix |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | System context, layers, ports, events, ledger, replay, testing |
| [`docs/API.md`](docs/API.md) | REST contract: endpoints, schemas, errors, pagination, idempotency |
| [`docs/DATABASE.md`](docs/DATABASE.md) | Proposed PostgreSQL schema, keys, indexes, immutability |
| [`docs/ADMIN.md`](docs/ADMIN.md) | Admin panel screens and their exact API dependencies |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Auth boundaries, secrets, rate limiting, audit, redaction |
| [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) | Setup, commands, migrations, Git workflow, coordination |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | Decision register — what is settled and what is not |
| [`backend/README.md`](backend/README.md) | Backend ownership, layers, setup, limitations |
| [`frontend/README.md`](frontend/README.md) | Frontend ownership, structure, setup, limitations |

## Open decisions

Several business rules are **not decided** and are marked `PROPOSED — DECISION REQUIRED` in the docs —
for example position mode (one-way vs hedge), margin mode, contract sizing, fee model, funding
simulation, liquidation handling, and the authentication strategy. Do not implement these by guessing;
see [`docs/DECISIONS.md`](docs/DECISIONS.md).

## License

Not yet chosen. See `docs/DECISIONS.md` ADR-021.
