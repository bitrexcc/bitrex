# Frontend (`frontend/`)

Owned by **Person B**. Only Person B's agent may modify files in this directory. Read
[`../AGENTS.md`](../AGENTS.md) and [`AGENTS.md`](AGENTS.md) first.

Next.js (App Router) + React + TypeScript (strict) + Tailwind CSS. The frontend is a
**presentation layer only**: it renders documented API data, collects input, and never computes or
owns financial state.

## Status

Implemented against the contract in [`../docs/API.md`](../docs/API.md). The backend does not exist
yet, so the app runs against either:

- `NEXT_PUBLIC_DATA_MODE=api` — the real HTTP adapter. Failures are shown as failures.
- `NEXT_PUBLIC_DATA_MODE=mock` — a deterministic demo adapter, marked **DEMO** in a permanent
  banner. Default in development; refused in a production build unless `NEXT_PUBLIC_ALLOW_MOCK=true`.

Nothing silently falls back from API mode to demo data.

## Routes

```text
/                     entry / marketing page (redirects authenticated users to /dashboard)
/login  /register      authentication
/dashboard             account overview, positions, working orders, recent executions
/markets               instrument catalogue and quotes
/trade/[symbol]        trading terminal: chart, order entry, depth, positions/orders/fills
/assets                balances, account, cursor-paginated ledger
/orders /positions     working orders and exposure, with cancel / close dialogs
/trade-history         immutable executions
/profile /settings     read-only identity, session and data-source configuration
/subscription          plan, subscription state, resolved entitlements
/admin                 overview, users (list + detail), events, orders, positions, trades,
                       system, feature flags, audit trail
```

## Setup

```bash
cd frontend
npm ci
cp .env.example .env.local     # demo mode by default; see the file for API mode
npm run dev
```

Demo credentials (mock mode only): `trader@bitrex.test` / `DemoPassword123!` and
`admin@bitrex.test` / `AdminPassword123!`.

## Commands

```bash
npm run dev            # local dev server
npm run typecheck      # tsc --noEmit (strict)
npm run lint           # ESLint
npm run format:check   # Prettier (Markdown excluded)
npm run test           # Vitest + Testing Library
npm run build          # production build
```

## Architecture

```text
app/                     routing and page composition only
components/ui/           presentational primitives (button, dialog, table, select, …)
components/layout/       shells, navigation, user menu, demo banner
components/trading/      chart, order book, order entry, tables, terminal composition
features/<domain>/       query hooks, schemas, feature forms
lib/api/                 contract types, HTTP adapter, mock adapter, error normalisation
lib/auth/                in-memory token store, auth context, route guards (UX only)
lib/config/              public environment parsing
types/                   wire envelopes + typed contract projection
tests/                   API, formatting, and component tests
```

- **One adapter boundary.** Pages call feature hooks; hooks call `api`; `api` is either
  `http-adapter.ts` or `mock/adapter.ts`, selected once by configuration.
- **Documented endpoints only.** Paths live in `lib/api/endpoints.ts` and match `docs/API.md`.
- **Errors are normalised** to `ApiError` (`status`, `code`, `message`, `details`, `requestId`).
  UI branches on `code`, never on message text.
- **Auth state** is in memory only; the refresh cookie is HttpOnly. Guards redirect for UX; the API
  enforces every role and ownership check.
- **No financial arithmetic.** Decimal strings are formatted without `Number`, except screen
  coordinates in the candle chart (documented inline).

## Contract gaps (reported, not invented)

The terminal cannot show candles, order-book depth, or 24h statistics because `docs/API.md` defines
no such endpoints. In `api` mode those panels explain the gap; in `mock` mode they show labelled demo
data. The full request is in
[`change-requests/2026-10-30-market-chart-and-depth.md`](change-requests/2026-10-30-market-chart-and-depth.md),
together with missing daily-PnL and admin-summary aggregates.

## Real-time

There is no streaming endpoint in the contract. Quotes poll every 15s, system status every 30s, and
the UI says so. No WebSocket/SSE connection is faked.

## Limitations

- Admin totals for "registered users" and daily realized PnL are absent from the contract and shown
  as unavailable rather than computed client-side.
- The demo adapter keeps state in memory/sessionStorage; reloading resets registrations and orders.
- Marketing statistics, testimonials, and fabricated prices are deliberately absent.
- No payment, withdrawal, deposit, or account-deletion UI exists — none has a documented endpoint.
