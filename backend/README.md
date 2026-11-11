# Bitrex Backend

Python / FastAPI backend for the Bitrex crypto futures paper trading simulator.

> **Status: foundation slice — not a complete backend.**
> Implemented and tested: the pure domain model (decimal policy, error registry, double-entry
> ledger, event envelope, order state machine), the port catalogue, six use cases, the real
> clock/UUIDv7/logging adapters, the HTTP error contract with correlation IDs, and
> `GET /api/plans`.
>
> **Not implemented:** authentication and sessions, database persistence, migrations, market data,
> orders, positions, fees, funding, margin, liquidation, admin user management, and every other
> documented route. Each one is gated by a `DECISION REQUIRED` ADR — see
> [`docs/proposals/2026-11-11-adr-decisions-required.md`](docs/proposals/2026-11-11-adr-decisions-required.md).
>
> `uvicorn bitrex.presentation.app:app` will fail: the module exposes a factory,
> `create_app()`, not a module-level `app`, and no lifespan/DB is configured yet.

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
| Language | Python 3.12+ | in use |
| Web framework | FastAPI | app factory + middleware + error handlers + 1 route |
| Validation | Pydantic v2 | transport schemas for `GET /api/plans` and the error envelope |
| ORM | SQLAlchemy 2 (async) | dependency declared, **no models** |
| Migrations | Alembic | dependency declared, **no revisions** |
| Database | PostgreSQL 16+ | **not connected** |
| Tests | pytest (+ pytest-asyncio) | **143 tests, all passing** |
| Lint/format | Ruff | clean |
| Types | mypy (strict on `src/bitrex`) | clean, 35 files |
| Packages | uv | declared; this session used `pip` (see below) |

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
reads and no id generation outside an injected port.

**Infrastructure implements ports declared by inner layers.** Dependency inversion is the rule; a use
case never knows a Postgres class exists.

**Presentation is thin.** A handler validates, calls one use case, and maps the result or error.

Full rules and the dependency matrix: [`AGENTS.md`](AGENTS.md) §3–§4 ·
[`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) §3.

---

## Setup

```bash
cd backend
uv sync                 # create .venv, install declared dependencies
cp .env.example .env    # fill in local values (never commit .env)
```

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

> **Environment note from this session.** `uv` was not available on the machine and the PyPI TLS
> proxy was intermittent, so checks ran with a local CPython 3.13 interpreter that already had the
> dependencies (`python -m ruff`, `python -m mypy`, `python -m pytest`). Two version differences
> from `pyproject.toml` exist in that interpreter: FastAPI **0.103.2** (declared `>=0.115`) and
> pytest **9.1.1** (declared `<9.0`). Both work, but `uv sync` is still the supported path.

---

## Running the app

```python
from bitrex.presentation.app import create_app

app = create_app()  # or create_app(container) to inject a test container
```

`create_app()` returns a FastAPI instance with:
`CorrelationIdMiddleware`, the four exception handlers, and the `/api/plans` router.
`/docs`, `/redoc` and `/openapi.json` are intentionally disabled: ADR-004 requires every endpoint
to be documented under `/api/`, and the OpenAPI mirror is generated once routes exist.

---

## Checks

```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run python scripts/check_architecture.py
```

Result of the last actual run in this session:

| Command | Result |
| --- | --- |
| `ruff check .` | **All checks passed** |
| `ruff format --check .` | **55 files already formatted** |
| `mypy` | **Success: no issues found in 35 source files** |
| `pytest` | **143 passed** |
| `python scripts/check_architecture.py` | **OK: no layer violations** (domain=7, application=8, infrastructure=6, presentation=13, root=1) |
| `alembic upgrade head` | Not run — no revisions exist |
| `uvicorn ...` | Not run — no module-level `app` and no database configured |

Do not read this as "the backend works". Trading, auth, persistence and market data do not exist.

---

## Directory map

```text
backend/
├── AGENTS.md                  # backend rules (read first)
├── README.md
├── pyproject.toml             # deps, ruff, mypy, pytest
├── .env.example               # placeholders only
├── docs/proposals/            # shared-contract proposals (not applied)
├── migrations/
│   ├── README.md              # Alembic workflow; no revisions yet
│   └── versions/              # empty
├── scripts/
│   └── check_architecture.py  # layer boundary enforcement
├── tests/
│   ├── fakes/                 # deterministic doubles for every port
│   ├── unit/                  # domain, use cases, ports, error envelope
│   ├── integration/           # HTTP surface over an in-process ASGI transport
│   └── architecture/          # boundary check as a test
└── src/bitrex/
    ├── domain/                # exceptions, value_objects, ledger, events, state_machines, entities
    ├── application/           # ports, dto, use_cases/
    ├── infrastructure/        # config, clock, ids, observability, plans
    └── presentation/          # app, middleware, errors, schemas/, routers/, wiring/
```

---

## Current limitations

1. **No authentication.** No hashing adapter, no tokens, no sessions, no `get_current_user`
   (ADR-017).
2. **No database access.** No SQLAlchemy models, no session factory, no Alembic revisions.
3. **No market data.** `IMarketDataProvider` is declared; no adapter exists (ADR-014).
4. **No trading.** Orders, positions, fills, fees, funding, margin and liquidation are absent
   (ADR-006/007/009/010/011/012/023/024).
5. **One route only.** `GET /api/plans`. Every other documented endpoint is gated.
6. **Admin endpoints absent.** Admin user management needs auth (ADR-017) and role provisioning
   (ADR-022); `POST /api/admin/users/{userId}/roles` must not be implemented until ADR-022.
7. **`GET /api/account/balance` is not served.** `equity`/`unrealizedPnl` need ADR-006/011, so
   `GetDerivedBalance` returns only ledger-derived figures and stays unwired.

---

## Related documentation

| Document | Why |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Backend-specific rules and layer responsibilities |
| [`docs/proposals/2026-11-11-adr-decisions-required.md`](docs/proposals/2026-11-11-adr-decisions-required.md) | What is blocked and the decisions needed |
| [`../docs/API.md`](../docs/API.md) | The contract to implement |
| [`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) | Layers, ports, ledger, events, replay |
| [`../docs/DATABASE.md`](../docs/DATABASE.md) | Schema to persist into |
| [`../docs/SECURITY.md`](../docs/SECURITY.md) | Auth, validation, audit, redaction |
| [`../docs/DECISIONS.md`](../docs/DECISIONS.md) | What is decided, what is not |
| [`../docs/DEVELOPMENT.md`](../docs/DEVELOPMENT.md) | Setup, migrations, Git workflow |
