# Bitrex Backend

Python / FastAPI backend for the Bitrex crypto futures paper trading simulator.

> **Status: scaffold only.** This directory contains the layer structure, tooling configuration, and an
> import-boundary checker. There is **no** FastAPI application, no route, no database model, no
> repository, no use case, and no trading logic. `src/bitrex/` contains four empty packages.
> `uvicorn bitrex.presentation.app:app` will fail because `app` does not exist.

---

## Ownership

**Person A** owns this directory. Person A's agent may create and modify files **only** inside
`backend/`.

- Do not modify `frontend/`, `docs/`, root configuration (`AGENTS.md`, `.gitignore`, `.editorconfig`,
  `.gitattributes`, `scripts/`, `.github/`).
- Shared contract changes are proposed in `backend/docs/proposals/` and approved by a human before
  implementation. See root [`AGENTS.md`](../AGENTS.md) §8.
- Rules: [`AGENTS.md`](AGENTS.md) (backend) and [`../AGENTS.md`](../AGENTS.md) (repository).

---

## Stack

| Concern | Choice | Status |
| --- | --- | --- |
| Language | Python 3.12+ | declared |
| Web framework | FastAPI | dependency declared, no app |
| Validation | Pydantic v2 | dependency declared |
| ORM | SQLAlchemy 2 (async) | dependency declared, no models |
| Migrations | Alembic | dependency declared, no revisions |
| Database | PostgreSQL 16+ | not connected |
| Tests | pytest (+ pytest-asyncio) | configured, 0 tests |
| Lint/format | Ruff | configured |
| Types | mypy (strict on `src/bitrex`) | configured |
| Packages | uv | declared |

Authentication libraries are **deliberately absent** — the auth strategy is `DECISION REQUIRED`
(`../docs/DECISIONS.md` ADR-017). They are added with that decision, not before it.

---

## Architecture: four layers

```text
Presentation  ──▶  Application  ──▶  Domain
      └────────▶  Infrastructure ──┘
```

| Layer | Directory | Responsibility | May import |
| --- | --- | --- | --- |
| **Domain** | `src/bitrex/domain/` | Entities, value objects, invariants, domain events, policies, pure services | Domain + stdlib only |
| **Application** | `src/bitrex/application/` | Use cases, commands/queries, ports, DTOs, transaction boundaries | Domain, Application, stdlib |
| **Infrastructure** | `src/bitrex/infrastructure/` | Postgres repositories, market data adapter, auth adapter, entitlement adapter, event store | Domain, Application, Infrastructure, third-party |
| **Presentation** | `src/bitrex/presentation/` | FastAPI app, routes, schemas, auth dependencies, error mapping, DI wiring | Application, Domain, Presentation, third-party, Infrastructure **only in `wiring/`** |

**Domain is pure.** No FastAPI, no SQLAlchemy, no Pydantic transport models, no DB drivers, no clock
reads outside an injected `IClock`.

**Infrastructure implements ports declared by inner layers.** Dependency inversion is the rule; a use
case never knows a Postgres class exists.

**Presentation is thin.** A handler validates, calls one use case, and maps the result or error. No
business logic, no calculations, no repository access.

Full rules and the dependency matrix: [`AGENTS.md`](AGENTS.md) §3–§4 ·
[`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) §3.

---

## Expected responsibilities

When implemented, this backend will be the **sole authority** for:

- authentication and session handling,
- authorization, including the admin role on every `/api/admin/*` route,
- every financial calculation: balances, margin, fees, funding, PnL, liquidation,
- the virtual ledger (append-only, balances derived, corrections as compensating entries),
- the event log (append-only, versioned payloads, correlation/causation),
- entitlement and feature-flag evaluation,
- market data ingestion through a provider port.

The frontend will display these numbers; it will never compute them.

---

## Setup

```bash
cd backend
uv sync                 # create .venv, install declared dependencies
cp .env.example .env    # fill in local values (never commit .env)
```

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

---

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
uv run python scripts/check_architecture.py
```

What runs **today**:

| Command | Result today |
| --- | --- |
| `python scripts/check_architecture.py` | **Passes** — no violations in an empty scaffold. It is a real AST-based check and will fail as soon as a layer rule is broken. Runs with the stdlib alone. |
| `uv run ruff check .` | Runs; lints an almost-empty tree |
| `uv run mypy src` | Runs; type-checks empty packages |
| `uv run pytest` | Runs; collects **0 tests** |
| `uv run alembic upgrade head` | No-op — no revisions exist |
| `uv run uvicorn bitrex.presentation.app:app` | **Fails** — there is no app |

Do not report these as "the backend works". The only thing that is verified is that the boundary checker
and linters run.

---

## Directory map

```text
backend/
├── AGENTS.md                  # backend rules (read first)
├── README.md
├── pyproject.toml             # deps, ruff, mypy, pytest
├── .env.example               # placeholders only
├── migrations/
│   ├── README.md              # Alembic workflow; no revisions yet
│   └── versions/              # empty
├── scripts/
│   └── check_architecture.py  # layer boundary enforcement
├── tests/
│   ├── unit/
│   ├── integration/
│   └── architecture/
└── src/bitrex/
    ├── domain/                # empty package
    ├── application/           # empty package
    ├── infrastructure/        # empty package
    └── presentation/          # empty package
```

---

## Current limitations

1. **No application.** No `app.py`, no routers, no lifespan, no middleware.
2. **No database access.** No SQLAlchemy models, no session factory, no Alembic revisions.
3. **No authentication.** No hashing, no tokens, no sessions, no dependencies.
4. **No domain model.** No `Order`, `Position`, `Money`, no invariants.
5. **No ports.** The port catalogue in `../docs/ARCHITECTURE.md` §4.2 is a plan, not code.
6. **No tests.** `pytest` collects zero items.
7. **No ledger or event store.** Documented in `../docs/DATABASE.md`, not implemented.
8. **Undecided business rules block implementation** — see `../docs/DECISIONS.md`. Position mode,
   margin mode, fee model, funding, liquidation, quantity units, and authentication are all
   `DECISION REQUIRED`.

---

## Related documentation

| Document | Why |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Backend-specific rules and layer responsibilities |
| [`../docs/API.md`](../docs/API.md) | The contract to implement |
| [`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) | Layers, ports, ledger, events, replay |
| [`../docs/DATABASE.md`](../docs/DATABASE.md) | Schema to persist into |
| [`../docs/SECURITY.md`](../docs/SECURITY.md) | Auth, validation, audit, redaction |
| [`../docs/DECISIONS.md`](../docs/DECISIONS.md) | What is decided, what is not |
| [`../docs/DEVELOPMENT.md`](../docs/DEVELOPMENT.md) | Setup, migrations, Git workflow |
