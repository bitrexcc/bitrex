# Development guide

This document describes how to set up, run, and verify the repository, and it is explicit about the
difference between **what works today** and **what requires implementation first**.

> Current state: **scaffold only.** There is no application code. No server starts, no page renders,
> no test exercises product behaviour. Commands below are labelled accordingly.

---

## 1. Prerequisites

| Tool | Version | Needed for | Present in the Cloud VM |
| --- | --- | --- | --- |
| Python | 3.12+ | Backend | 3.12.3 |
| [`uv`](https://docs.astral.sh/uv/) | latest | Backend deps and commands | 0.12.5 |
| Node.js | 20+ LTS | Frontend | 24.x |
| npm | 10+ | Frontend deps and scripts | 11.x |
| PostgreSQL | 16+ | Persistence work (not yet) | not required yet |
| Git | 2.40+ | Version control | yes |

No Redis, message broker, container runtime, or cloud service is required or configured. Do not add
one without an accepted decision in [`DECISIONS.md`](DECISIONS.md).

---

## 2. Repository setup

```bash
git clone https://github.com/bitrexcc/bitrex.git
cd bitrex
```

Read, in order: [`../AGENTS.md`](../AGENTS.md), [`API.md`](API.md), [`ARCHITECTURE.md`](ARCHITECTURE.md),
then your workspace's `AGENTS.md`.

---

## 3. Backend setup (`backend/`, Person A)

```bash
cd backend
uv sync                      # creates .venv from pyproject.toml + uv.lock
cp .env.example .env         # placeholder values; edit locally, never commit
```

The declared dependencies in `backend/pyproject.toml` are the contract for the stack
(FastAPI, Pydantic, SQLAlchemy 2, Alembic, psycopg, pytest, Ruff, mypy). Nothing in `src/bitrex/` is
implemented, so there is nothing to import or serve yet.

Environment: `uv` manages the virtualenv; never commit `.venv/` or `.env`. `backend/.env.example`
documents every variable with placeholder values only.

**Commands that work today**

```bash
uv run python -m tools.check_architecture    # layer/import boundary check (stdlib only)
uv run ruff check .                          # lint the scaffold
uv run ruff format --check .                 # formatting check
uv run mypy src tools tests                  # type-check the scaffold and tooling
uv run pytest                                # runs the tooling tests only
```

`pytest` currently covers the architecture checker's fixture rules (§5) — it does not test product
behaviour, because none exists.

**Commands that do not work yet, by design**

```bash
uv run uvicorn bitrex.presentation.app:app --reload   # no app factory implementation
uv run alembic upgrade head                           # no migrations
```

They will work when the corresponding feature lands: application factory + first router, and the
first migration. Until then, do not add stub servers or empty migrations to make them "work".

---

## 4. Frontend setup (`frontend/`, Person B)

```bash
cd frontend
npm ci                       # reproducible install from package-lock.json
cp .env.example .env.local   # placeholder values only
```

**Commands that work today**

```bash
npx tsc --noEmit             # TypeScript strict type-check of the scaffold
npm run lint                 # ESLint over the scaffold
npm run format:check         # Prettier check
```

**Commands that do not work yet**

```bash
npm run dev                  # no routes/pages implemented
npm run build                # Next.js needs at least one page; none exists
npm run test                 # no frontend tests yet
```

`npm run test` is wired to Vitest and will fail with "no test files found" until the first test is
added — that is an intentional empty state, not a passing suite. Add real tests before wiring CI.

Never add a placeholder page or a fabricated API response to make `dev`/`build` green; the first
route ships with the first feature.

---

## 5. Environment variables

- Templates are authoritative for names: `backend/.env.example`, `frontend/.env.example`.
- Real values live only in untracked local files (`.env`, `.env.local`) or the deployment platform's
  secret store. `.gitignore` excludes them and whitelists the templates.
- Never commit a real secret, print one in logs, paste one into a chat, or put one in a test fixture.
- Backend reads configuration through a typed settings object (Pydantic settings) — not `os.environ`
  scattered through modules, and never inside `domain/`.
- Only `NEXT_PUBLIC_*` variables may reach the browser bundle; assume they are public. No secret may
  carry that prefix.
- Renaming or adding a variable is a contract change (coordinate; update examples and docs).

---

## 6. Running checks

| Check | Backend | Frontend | Meaningful today |
| --- | --- | --- | --- |
| Format | `uv run ruff format --check .` | `npm run format:check` | yes |
| Lint | `uv run ruff check .` | `npm run lint` | yes |
| Types | `uv run mypy src tools tests` | `npx tsc --noEmit` | yes (scaffold-level) |
| Tests | `uv run pytest` | `npm run test` | backend: tooling only; frontend: none yet |
| Architecture | `uv run python -m tools.check_architecture` | — | yes |
| Build | — | `npm run build` | no (no pages) |

Rules:

- Run the checks your change touches. Do not claim a check passed unless you ran it and read the
  result; include failures verbatim.
- A failing check is fixed at the cause. Do not disable a rule, add a blanket ignore, or skip a test
  to get green.
- No CI workflow is included yet. When added, it must run only checks that have meaningful targets,
  and each step must be able to fail. Adding a job that reports success while nothing is tested is
  prohibited.

---

## 7. Migrations

Not yet applicable: `backend/migrations/` has no revisions (see `backend/migrations/README.md`).

When persistence work starts:

```bash
uv run alembic revision --autogenerate -m "create <tables>"   # review the generated file
uv run alembic upgrade head
uv run alembic downgrade -1                                   # verify the rollback you wrote
```

Rules: PostgreSQL only (never SQLite), one linear history, forward-only, no editing of applied
revisions, financial tables created together with their constraints, triggers and grants. Destructive
changes require a two-step migration plus a documented rollback. Test migrations against a disposable
database before merging.

---

## 8. Git, branches, and pull requests

- Branch naming: `feat/backend-<topic>`, `feat/frontend-<topic>`, `fix/<topic>`, `docs/<topic>`,
  `chore/<topic>`.
- Commits: Conventional Commits, imperative, scoped by area:
  `feat(backend): add order idempotency port`,
  `docs(api): define order cancellation semantics`.
- Keep commits coherent; do not mix contract changes, refactors, and features.
- Never commit, push, force-push, rebase shared branches, or rewrite history without explicit human
  instruction.
- Do not commit generated artifacts (`node_modules`, `.next`, `.venv`, caches, coverage).
- PR description must state: what changed, which docs were consulted, commands actually run with
  results, open questions, and whether any shared contract is touched.

### Review checklist (both sides)

1. Ownership respected — the PR touches only the author's workspace, or has a coordinated contract
   change.
2. No invented endpoint, field, error code, env var, column, or business rule.
3. No `float` in a financial path; no client-trusted financial value.
4. Layer boundaries hold (backend) and no financial logic in UI (frontend).
5. Errors handled: loading/empty/error/unauthorized on new screens; generic auth errors preserved.
6. Tests exist for new behaviour, including negative/authorization paths where relevant.
7. No secrets, no debug logging of tokens or passwords.
8. Documentation updated through the coordination process — not edited unilaterally.

---

## 9. Two-agent coordination

```text
Person A (backend/)                        Person B (frontend/)
        │                                          │
        │  contract question?                      │
        ├──▶ backend/change-requests/<date>-<slug>.md
        │                                          │
        │        maintainer reviews + updates docs/API.md
        │                                          │
        └──────── both implement against the updated contract ────────┘
```

Practical rules:

- Never edit the other side's directory, `docs/**`, or root config. Reading is fine.
- Blocking questions go into a change request file, not into speculative code.
- If a contract change is required, the contract is updated **before** either implementation, and
  both sides ship against the same version.
- If an answer is missing, mark `PROPOSED — DECISION REQUIRED` and ask; do not encode a guess.
- When backend response shapes change, the frontend must not "adapt defensively" to an undocumented
  shape — that hides drift. Report it.
- Shared decisions (auth strategy, position model, margin, fees) require a `DECISIONS.md` entry with
  a named responsible human.

### Local cross-testing before integration

When both sides exist, the backend exposes the documented contract; the frontend runs against a
locally running backend with the deterministic market-data provider, not against fabricated prices.
Until then, no cross-testing is possible and none should be simulated.

---

## 10. Expected workflow for a feature

1. Read `AGENTS.md`, `docs/API.md`, the relevant architecture section, and the relevant ADR entries.
2. Confirm the decision status of anything you are touching. If `DECISION REQUIRED`, stop and ask.
3. For shared changes, open a change request and wait for the contract update.
4. Implement in the smallest coherent slice: domain invariants → ports → use case → adapter → route
   (backend), or types/client → feature module → page (frontend).
5. Add tests at the level where the behaviour lives; include authorization and failure paths.
6. Run the checks that cover the change; record real output.
7. Report: files, behaviour, commands + results, unresolved questions, contract impact.

---

## 11. Troubleshooting

| Symptom | Likely cause | Action |
| --- | --- | --- |
| `uv sync` cannot resolve | Network/registry restrictions or an invalid requirement | Check `pyproject.toml`; do not loosen pins blindly |
| `ruff`/`mypy` not found | Environment not synced | `uv sync` |
| `next: command not found` | Dependencies not installed | `npm ci` in `frontend/` |
| `npm run build` fails with "no pages" | Expected: scaffold has no routes | Not a defect until a page exists |
| `pytest` collects nothing | No product code yet | Expected; only tooling tests exist |
| Architecture check fails after a refactor | A forbidden import edge | Fix the dependency direction, do not relax the rule |

---

## 12. What "done" means for documentation changes

- Cross-references resolve (no broken relative links, no references to renamed files).
- Endpoints mentioned anywhere exist in `API.md` with the same method and path.
- Table names mentioned anywhere match `DATABASE.md`.
- Decision references use real ADR ids and correct statuses.
- No claim that unimplemented behaviour works.
