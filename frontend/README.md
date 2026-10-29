# Bitrex Frontend

Next.js / TypeScript frontend for the Bitrex crypto futures paper trading simulator.

> **Status: scaffold only.** This directory contains empty route, component, feature, and library
> folders plus tooling configuration. There is **no** page, no component, no API client, and no
> `app/layout.tsx`. `npm run dev` will not render a working application, and `npm run typecheck` cannot
> run until dependencies are installed and source files exist.

---

## Ownership

**Person B** owns this directory. Person B's agent may create and modify files **only** inside
`frontend/`.

- Do not modify `backend/`, `docs/`, root configuration (`AGENTS.md`, `.gitignore`, `.editorconfig`,
  `.gitattributes`, `scripts/`, `.github/`).
- Shared contract changes are proposed in `frontend/docs/proposals/` and approved by a human before
  implementation. See root [`AGENTS.md`](../AGENTS.md) §8.
- Rules: [`AGENTS.md`](AGENTS.md) (frontend) and [`../AGENTS.md`](../AGENTS.md) (repository).

---

## Stack

| Concern | Choice | Status |
| --- | --- | --- |
| Framework | Next.js (App Router) | declared, no app |
| UI | React | declared |
| Language | TypeScript (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`) | configured |
| Lint | ESLint (`eslint-config-next`) | declared |
| Format | Prettier | declared |
| Tests | Vitest + Testing Library + jsdom | declared |
| Package manager | npm | no lockfile yet |

Dependencies are **declared but not installed**, and there is no `package-lock.json` yet. Person B
generates and commits the lockfile on first install.

---

## Responsibility

The frontend is a **presentation layer**. It:

- renders data returned by the backend,
- collects user input and sends it to documented endpoints,
- formats numbers for display,
- manages navigation, loading, empty, and error states,
- enforces route access for **UX only** (the backend enforces it for real).

It does **not**:

- compute PnL, margin, liquidation price, fees, funding, or balances,
- decide whether a trade is valid, affordable, or permitted,
- store financial state as the source of truth,
- talk to a database,
- hold secrets.

Every financial number on screen comes from the API. The backend is the sole authority
([`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) §2).

---

## Structure

```text
frontend/
├── AGENTS.md            # frontend rules (read first)
├── README.md
├── package.json
├── tsconfig.json
├── .env.example         # NEXT_PUBLIC_* placeholders only
├── app/
│   ├── (auth)/          # login, register
│   ├── (dashboard)/     # trading, account, positions
│   └── admin/           # admin panel (docs/ADMIN.md)
├── components/
│   ├── ui/              # generic primitives
│   ├── layout/          # shell, nav
│   ├── trading/         # trading presentational components
│   └── admin/           # admin presentational components
├── features/
│   ├── auth/  market/  account/  orders/  positions/  trades/  subscriptions/
├── lib/
│   ├── api/             # the ONLY place that calls fetch
│   ├── auth/            # session state, guards
│   └── config/          # env parsing, constants
├── types/               # shared + API contract types
├── public/              # static assets
└── tests/               # setup, fixtures
```

**Dependency direction:** `app/ → features/ → lib/, types`, and `components/` receives props only.

---

## Setup

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Requires Node.js 20+.

> `npm run dev` will fail or render nothing useful today: there is no `app/layout.tsx` or
> `app/page.tsx`. That is expected — this is a scaffold.

---

## Checks

```bash
npm run lint          # ESLint
npm run format:check  # Prettier
npm run typecheck     # tsc --noEmit
npm run test          # Vitest
```

**None of these have been run**, because dependencies are not installed and there are no source files.
Do not report them as passing.

---

## Conventions (summary)

| Topic | Rule |
| --- | --- |
| API access | Only through `lib/api/`. Only documented endpoints. |
| Money | `string`, always. Never `number`, never `parseFloat` for math. |
| Errors | Branch on `error.code`, never on `error.message`. |
| Auth | `GET /api/auth/me` is the identity source; never decode a token for identity. |
| Async UI | Loading, empty, error, and stale states for every surface. |
| Admin | Under `app/admin/`, endpoints from `docs/ADMIN.md` §7 only. |
| Business logic | None. Ever. The backend owns every financial number. |
| Mocks | Test fixtures only. Never in production code paths. |
| Types | Provisional hand-written types until OpenAPI generation exists. |

Full rules: [`AGENTS.md`](AGENTS.md).

---

## Current limitations

1. **No application.** No `layout.tsx`, no `page.tsx`, no route group content.
2. **No components.** All component folders are empty.
3. **No API client.** `lib/api/` is empty — no `fetch` wrapper, no error normalization.
4. **No types.** `types/` is empty; no provisional contract types exist yet.
5. **No tests.** `tests/` holds no test files.
6. **No lockfile.** `npm install` has not been run; dependency versions are ranges, not pins.
7. **No OpenAPI schema to generate from.** The backend has no routes, so `/api/openapi.json` does not
   exist.
8. **Undecided contract areas** — position mode, margin mode, fee/funding display, TP/SL amendment, and
   the real-time transport are `DECISION REQUIRED` (`../docs/DECISIONS.md`). Screens that depend on them
   cannot be finished.

---

## Related documentation

| Document | Why |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | Frontend-specific rules and conventions |
| [`../docs/API.md`](../docs/API.md) | The contract — every field you render |
| [`../docs/ADMIN.md`](../docs/ADMIN.md) | Admin screens and their endpoints |
| [`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) | What the frontend is not responsible for |
| [`../docs/SECURITY.md`](../docs/SECURITY.md) | Token handling, redaction, no secrets in the client |
| [`../docs/DECISIONS.md`](../docs/DECISIONS.md) | What is undecided and blocks UI work |
