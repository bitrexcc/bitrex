# Frontend (`frontend/`)

Owned by **Person B**. Only Person B's agent may modify files in this directory. Read
[`../AGENTS.md`](../AGENTS.md) and [`AGENTS.md`](AGENTS.md) first.

Next.js (App Router) + React + TypeScript in strict mode, with ESLint and Prettier. The frontend is a
**presentation layer only**: it renders documented API data, collects input, and never computes or
owns financial state.

## Status: scaffold only

There is **no UI**: no pages, layouts, components, API clients, auth flow, trading screens, or admin
screens. The route groups and feature directories are reserved and empty.

What exists today:

| Item | Purpose |
| --- | --- |
| `package.json` + `package-lock.json` | Declared stack and reproducible install |
| `tsconfig.json` | TypeScript in strict mode, `@/*` path alias |
| `eslint.config.mjs`, `.prettierrc.json` | Lint/format configuration |
| `vitest.config.ts` | Test runner configuration (no tests yet) |
| `types/api.ts` | Shared error/pagination envelopes only — no resource shapes |
| `.env.example` | Public configuration names; no secrets |
| `app/`, `components/`, `features/`, `lib/`, `public/`, `tests/` | Reserved structure |

## Intended structure

```text
frontend/
├── app/
│   ├── (auth)/            # sign-in / registration routes
│   ├── (dashboard)/        # authenticated application routes
│   └── admin/             # admin panel routes (docs/ADMIN.md)
├── components/
│   ├── ui/                # presentational primitives
│   ├── layout/            # shells, navigation
│   ├── trading/           # trading widgets (display only)
│   └── admin/             # admin widgets
├── features/              # auth, market, account, orders, positions, trades, subscriptions
├── lib/
│   ├── api/               # API clients, error mapping, pagination helpers
│   ├── auth/              # session/auth state, guards (UX only)
│   └── config/            # public runtime configuration
├── types/                 # wire types (envelopes now, generated resource types later)
├── public/
└── tests/
```

## Setup and commands

```bash
cd frontend
npm ci
cp .env.example .env.local
```

Working today:

```bash
npx tsc --noEmit        # strict type-check of the scaffold
npm run lint            # ESLint
npm run format:check    # Prettier check
```

Not working yet — because nothing is implemented:

```bash
npm run dev             # no routes exist
npm run build           # Next.js needs at least one page
npm run test            # no test files yet (empty suite fails by design)
```

Do not add a placeholder page, fake data, or `passWithNoTests` to make these commands "work".

## Boundaries

- **API only.** Consume the endpoints documented in [`../docs/API.md`](../docs/API.md). No
  undocumented routes, no direct database access, no fabricated successful responses.
- **No financial logic.** No PnL, margin, fee, liquidation, leverage or balance arithmetic in
  components, hooks or utilities. Display what the API returns; format decimal strings without
  converting them to `number`.
- **No authoritative UI state.** Server responses win; UI state is a cache/view model and must
  reconcile explicitly.
- **Admin is server-authorized.** Hiding routes or buttons is a convenience, never a security
  control.
- **No secrets.** Only `NEXT_PUBLIC_*` values reach the browser, and they are public.

## Current limitations

- No pages, so `next dev`/`next build` have nothing to serve.
- No API client and no generated resource types (the OpenAPI document does not exist yet).
- No tests, because there is no behaviour to assert.
- No authentication flow; the proposed auth/session model is still a decision (ADR-0005).
- Real-time transport (polling vs SSE vs WebSocket) is undecided (ADR-0021); nothing assumes one.

## Documentation

- [`../docs/API.md`](../docs/API.md) — the contract
- [`../docs/ADMIN.md`](../docs/ADMIN.md) — admin screens and their endpoints
- [`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) — system design
- [`../docs/DEVELOPMENT.md`](../docs/DEVELOPMENT.md) — workflow and commands
- [`../docs/SECURITY.md`](../docs/SECURITY.md) — auth and data-handling rules
