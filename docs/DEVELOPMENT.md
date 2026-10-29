# Development Guide

How to set up, run checks, and work in this repository — including what honestly works today and what
does not.

**Status: the application is not implemented.** Most commands below are configured but have nothing to
run against yet. §9 is the authoritative table of what actually works right now.

---

## 1. Prerequisites

| Tool | Version | Purpose |
| --- | --- | --- |
| Git | 2.40+ | Version control |
| Python | 3.12+ | Backend |
| [uv](https://docs.astral.sh/uv/) | latest | Python dependency and virtualenv management |
| Node.js | 20+ | Frontend |
| npm | 10+ | Frontend dependencies (the lockfile is npm's) |
| PostgreSQL | 16+ | Database — **not needed yet** (no migrations exist) |

Optional: `psql` for manual database inspection once migrations exist.

> Do not install Redis, Kafka, Docker orchestration, or any external service. Nothing in the current
> design requires them, and `AGENTS.md` §1.9 forbids adding them without a recorded decision.

---

## 2. Repository setup

```bash
git clone <repository-url> bitrex
cd bitrex
```

The repository is a single tree with two implementation workspaces:

```text
backend/    Person A
frontend/   Person B
docs/       shared, authoritative
scripts/    shared repository tooling
```

There is no monorepo tool (no Nx, no Turborepo). The two workspaces are independent; sharing is through
`docs/API.md`, not through code.

---

## 3. Backend setup (Person A)

```bash
cd backend
uv sync                 # creates .venv and installs declared dependencies
cp .env.example .env    # then fill in local values
```

- Python version and dependencies are declared in `backend/pyproject.toml`.
- `uv` is the only supported package manager. Do not `pip install` into the project environment, and do
  not commit `.venv/`.
- The package is `bitrex`, rooted at `backend/src/bitrex/` (src layout). Imports are absolute:
  `from bitrex.domain... import ...`.

**Database (only when migrations exist):**

```bash
createdb bitrex_dev
# DATABASE_URL in .env, then:
uv run alembic upgrade head
```

Today `backend/migrations/versions/` is empty, so `alembic upgrade head` has nothing to apply. Do not
generate the whole proposed schema (`docs/DATABASE.md`) as one migration — migrations are authored per
feature.

---

## 4. Frontend setup (Person B)

```bash
cd frontend
npm install
cp .env.example .env.local
```

- `package.json` declares the intended toolchain (Next.js, React, TypeScript, ESLint, Prettier, Vitest).
  **Dependencies are declared but not installed in this scaffold**, and there is no `package-lock.json`
  yet — Person B generates it on first install and commits it.
- `npm` is the package manager. Do not introduce a second lockfile (no `yarn.lock`, no `pnpm-lock.yaml`).
- TypeScript is `strict`. Do not weaken `strict`, `noUncheckedIndexedAccess`, or `noImplicitAny` to make
  a build pass.

---

## 5. Environment variables

| File | Committed? | Contents |
| --- | --- | --- |
| `backend/.env.example` | **yes** | Placeholder values and comments only |
| `backend/.env` | no (git-ignored) | Local development values |
| `frontend/.env.example` | **yes** | Placeholder values, public (`NEXT_PUBLIC_*`) vars only |
| `frontend/.env.local` | no (git-ignored) | Local values |

Rules:

1. **Never commit a real secret.** Not in `.env`, not in a test fixture, not in a doc example, not in a
   commit message. If a secret is committed, rotate it — deleting the file does not remove it from
   history.
2. `.env.example` is the documentation of every variable: name, purpose, format, and a safe placeholder.
   Adding a variable means adding it to `.env.example` **and** to `docs/API.md`/`DEVELOPMENT.md` if it
   affects behavior others depend on.
3. Backend config is validated at startup: a missing required variable must fail loudly at boot, not at
   the first request that needs it.
4. `NEXT_PUBLIC_*` variables are embedded in the client bundle. **Never** put a secret behind that
   prefix. The frontend should hold no secrets at all.
5. Never invent a variable name in code without documenting it. `AGENTS.md` §1.3.

---

## 6. Checks: lint, format, type check, tests

### 6.1 Backend

```bash
cd backend

uv run ruff check .            # lint
uv run ruff format --check .   # format check (use `ruff format .` to apply)
uv run mypy src                # type check
uv run pytest                  # tests
uv run python scripts/check_architecture.py   # layer boundary check
```

Configuration lives in `backend/pyproject.toml`:

- Ruff: line length 100, target `py312`, rules include `E,F,I,N,UP,B,SIM,ASYNC,S` (bandit-style `S` is
  enabled to catch obvious security mistakes such as `assert` in production paths and hardcoded
  passwords).
- mypy: `strict` for `src/bitrex`, with per-module relaxation only where a third-party library lacks
  stubs — and each relaxation must carry a comment explaining why.
- pytest: `testpaths = ["tests"]`, `--strict-markers`, `--strict-config`. No `-k`-dependent suites.

### 6.2 Frontend

```bash
cd frontend

npm run lint          # ESLint
npm run format:check  # Prettier
npm run typecheck     # tsc --noEmit
npm run test          # Vitest (watch: npm run test:watch)
```

### 6.3 Repository-level

```bash
python scripts/check_docs.py             # doc consistency: links, endpoint references, ADR references
python backend/scripts/check_architecture.py
```

Both scripts are pure standard-library Python and run without installing anything.

---

## 7. Migration workflow

1. Change the model, then generate a revision:
   `uv run alembic revision --autogenerate -m "add orders table"`.
2. **Read the generated file.** Autogenerate misses constraint names, check constraints, partial
   indexes, and triggers. Fix by hand.
3. Verify `downgrade()` works, or add a comment explaining why the migration is irreversible.
4. Test forward and back on a scratch database.
5. One logical change per revision. Data migrations (seeds) are separate from schema migrations.
6. Never edit a migration that has been applied anywhere but your own machine. Add a new one.
7. Never run `alembic downgrade base` against a database that matters.

Locking note: creating an index on a populated table requires `CONCURRENTLY`, which cannot run inside a
transaction — use `op.execute` with an autocommit block and document it.

---

## 8. Git workflow

### 8.1 Branches

| Pattern | Use |
| --- | --- |
| `main` | Always working, always reviewable. No direct pushes once the team is two people. |
| `feat/backend/<topic>` | Person A feature work |
| `feat/frontend/<topic>` | Person B feature work |
| `docs/<topic>` | Shared documentation changes |
| `fix/<area>/<topic>` | Bug fixes |
| `chore/<topic>` | Tooling, dependencies, config |

Keep branches short-lived. Rebase on `main` before opening a PR; do not merge `main` into a feature
branch repeatedly (it makes history unreadable).

### 8.2 Commits

Conventional Commits, scoped by area:

```text
feat(backend): add order state machine transitions
fix(frontend): handle 409 on feature flag update
docs(api): propose order amend endpoint
chore(repo): enable ruff bandit rules
```

- One logical change per commit. A commit that touches `backend/` and `frontend/` should be a shared
  documentation change, and should say so.
- Commit messages explain **why**, not just what. The diff already says what.

### 8.3 Pull requests

- Title matches the commit convention.
- Description states: what changed, what was **not** changed, how it was verified (actual commands and
  results), and any contract impact.
- Every PR that changes behavior must state which documentation was updated, or why none was needed.
- A PR that changes `docs/API.md` must be reviewed by **both** people, because it affects both sides.
- **Never claim checks passed if they were not run.** Put the real command output in the description, or
  say "not run" and why.

### 8.4 What agents must not do

`AGENTS.md` §1.7: no commits, no pushes, no rebases, no history rewrites, no tags, unless the human
explicitly asked in that session. An agent prepares a change and reports it; the human commits.

---

## 9. Command status — what actually works today

Be precise about this. Nothing here should be described as "working" if it is not.

| Command | Works now? | Notes |
| --- | --- | --- |
| `python scripts/check_docs.py` | **Yes** | Pure stdlib; validates links, endpoint references, ADR references |
| `python backend/scripts/check_architecture.py` | **Yes** | Pure stdlib AST scan; passes trivially on the empty scaffold and fails on real violations |
| `cd backend && uv sync` | Yes, once `uv` is installed | Installs declared dependencies; installs no application |
| `uv run ruff check .` | Yes | Lints the (near-empty) backend tree |
| `uv run mypy src` | Yes | Type-checks an empty package |
| `uv run pytest` | Runs, collects **0 tests** | No tests exist yet; this is expected, not a pass to brag about |
| `uv run alembic upgrade head` | No-op | No revisions exist |
| `uv run uvicorn bitrex.presentation.app:app` | **No** | There is no FastAPI app to import |
| `cd frontend && npm install` | Yes, once Node is installed | Installs declared dependencies |
| `npm run lint` / `typecheck` / `test` | **Not yet** | No source files, no lockfile; Person B establishes these on first real work |
| `npm run dev` | **No** | No Next.js app exists |
| End-to-end application | **No** | Not implemented |

CI (`.github/workflows/ci.yml`) runs only the checks marked "Yes" above, plus a syntax check. It does
not pretend to run an application that does not exist.

---

## 10. How the two agents coordinate

### 10.1 Daily loop

1. Read `AGENTS.md`, `docs/API.md`, `docs/ARCHITECTURE.md`, and your workspace `AGENTS.md` **before**
   writing code. Every session.
2. Pick a task inside your ownership boundary.
3. If the task needs a shared change (contract, doc, root config), **stop** and write a proposal in your
   own directory: `backend/docs/proposals/<date>-<topic>.md`.
4. Implement, test, run the checks, report honestly.
5. Hand off with: what changed, what was verified (commands + results), what is still open, and any
   proposal that needs approval.

### 10.2 Contract-first sequencing

```text
1. Someone proposes a contract change  →  docs proposal
2. Human approves and updates docs/API.md
3. Backend implements the endpoint (Presentation schema matches API.md exactly)
4. Frontend implements the client against API.md / generated types
```

Never step 3 or 4 before step 2. The most expensive failure mode in a two-agent setup is both sides
implementing a plausible-but-different version of the same endpoint.

### 10.3 When the two sides disagree

- About an API shape: `docs/API.md` wins. If it is wrong, change it deliberately.
- About a business rule: `docs/DECISIONS.md` wins. If it is `DECISION REQUIRED`, ask the product owner —
  do not pick.
- About ownership: `AGENTS.md` §2 wins. Do not negotiate it in code.

### 10.4 Anti-patterns to refuse

- Editing the other side's files "just to make it compile".
- Changing a response field and telling the other side afterwards.
- Adding an undocumented endpoint because the UI needed it.
- Mocking a production endpoint and shipping it.
- Weakening a check (lint rule, type, test) to get green.
- Writing `docs/API.md` changes directly into a feature PR without review.

---

## 11. Troubleshooting

| Symptom | Cause | Fix |
| --- | --- | --- |
| `check_architecture.py` reports a violation | A module imports across a forbidden boundary | Move the code to the correct layer, or introduce a port. Do not add an exception to the checker. |
| `check_docs.py` reports an unknown endpoint | `ADMIN.md` references a path not in `API.md` | Add the endpoint to `API.md` first, then use it. |
| mypy complains about a library without stubs | Third-party gap | Add a narrow `[[tool.mypy.overrides]]` entry with a comment. Never set `ignore_missing_imports = true` globally. |
| Ruff `S` rule flags `assert` | Assertions are stripped under `-O` | Use an explicit exception in production code paths. |
| `Decimal` and `float` type error | Someone wrote `float` in a money path | Fix the arithmetic, do not cast. See `AGENTS.md` §4. |
| Alembic autogenerate produces a destructive diff | Model drift or a rename interpreted as drop+add | Hand-write the migration. |

---

## 12. Definition of done (per change)

Mirrors `AGENTS.md` §9. A change is done when:

- it stays inside its ownership boundary (or an approved proposal exists),
- it does not contradict `docs/API.md` / `ARCHITECTURE.md` / `DATABASE.md` / `DECISIONS.md`,
- money paths use `Decimal`/`NUMERIC` with explicit rounding,
- state transitions emit documented events,
- premium-capable use cases call the entitlement check,
- tests exist and were actually run,
- `check_architecture.py` and `check_docs.py` pass,
- the report states real command output, including anything that failed or was not run.
