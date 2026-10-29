# frontend/AGENTS.md — Frontend Rules (Person B)

Applies to everything under `frontend/`. The root [`AGENTS.md`](../AGENTS.md) still applies in full;
this file adds frontend-specific rules and relaxes none of them.

**Ownership: Person B and their agent only.** Do not modify `backend/`, `docs/`, root configuration, or
`scripts/` from here. See root `AGENTS.md` §2 and §8.

**Status: this frontend is a scaffold.** There are empty route, component, feature, and library
directories. There is no page, no component, no API client, and no build output. `npm run dev` will not
render anything meaningful because no Next.js app files exist yet.

---

## 1. Read before writing code

1. Root [`AGENTS.md`](../AGENTS.md).
2. [`../docs/API.md`](../docs/API.md) — **the** contract. Every field, code, and status you use comes
   from here.
3. [`../docs/ADMIN.md`](../docs/ADMIN.md) — admin screens and their exact endpoint dependencies.
4. [`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) §2 — what the frontend is and is not
   responsible for.
5. [`../docs/DECISIONS.md`](../docs/DECISIONS.md) — what is still undecided.

If a field or behavior you need is not in `docs/API.md`, **stop**. Do not invent it, do not guess a
field name, and do not build against a `PROPOSED — DECISION REQUIRED` shape as if it were final.

---

## 2. Directory structure and responsibilities

```text
frontend/
├── app/                     # Next.js App Router — routes only, thin
│   ├── (auth)/              # login, register
│   ├── (dashboard)/         # trading, account, positions
│   └── admin/               # admin panel (see docs/ADMIN.md)
├── components/
│   ├── ui/                  # generic presentational primitives (button, table, badge, dialog)
│   ├── layout/              # app shell, nav, headers
│   ├── trading/             # trading-specific presentational components
│   └── admin/               # admin-specific presentational components
├── features/                # feature logic: hooks, queries, local state, orchestration
│   ├── auth/  market/  account/  orders/  positions/  trades/  subscriptions/
├── lib/
│   ├── api/                 # the typed API client — the ONLY place that calls fetch
│   ├── auth/                # token/session handling, guards
│   └── config/              # env parsing, constants
├── types/                   # shared types, including the API contract types
├── public/                  # static assets
└── tests/                   # test setup, fixtures, integration-ish component tests
```

**Dependency direction inside the frontend:**

```text
app/  ──▶  features/  ──▶  lib/api, lib/auth, types
  │            │
  └────────────┴──▶  components/  (presentational; knows nothing about fetching)
```

- `components/` must not import from `features/` or `lib/api/`. A component receives props.
- `features/` may import `lib/` and `components/`.
- `app/` composes `features/` and `components/`. Route files stay thin.
- Only `lib/api/` calls `fetch`. A component or feature that calls `fetch` directly is a violation.

---

## 3. API client conventions

**One client. One place. Typed.**

```text
lib/api/client.ts        # base fetch wrapper: URL building, headers, error normalization, retries
lib/api/errors.ts        # ApiError class + error-code union + type guards
lib/api/auth.ts          # /api/auth/*
lib/api/market.ts        # /api/market/*
lib/api/account.ts       # /api/account/*
lib/api/orders.ts        # /api/orders/*
lib/api/positions.ts     # /api/positions/*
lib/api/trades.ts        # /api/trades/*
lib/api/subscriptions.ts # /api/plans, /api/subscription, /api/entitlements
lib/api/admin.ts         # /api/admin/*
lib/api/index.ts         # barrel export
```

Rules:

1. **Every path and method exists in `docs/API.md`.** No exceptions. If it is not documented, it is not
   callable.
2. **Money is a string.** `price`, `quantity`, `amount`, `fee`, `pnl`, `balance`, `margin`, `notional`
   are `string` in the types. Never `number`. Never `parseFloat` for arithmetic — only for display
   formatting, and preferably not even then (format the string with `Intl.NumberFormat` on a `BigInt`/
   decimal-safe path, or with a decimal library).
3. **One function per endpoint.** `getOrders(params)` — not a generic `request('orders')`. The function
   owns the path, the query serialization, and the response type.
4. **Query serialization is explicit.** Repeated parameters (`status=open&status=filled`) are built
   deliberately; do not rely on `URLSearchParams` guessing array semantics.
5. **No retry on non-idempotent calls** without an `Idempotency-Key`. For `POST /api/orders`,
   `POST /api/positions/{id}/close`, and admin block/unblock, the key is generated **once** per user
   action and reused across retries of that same action. A new user action ⇒ a new key.
6. **The client never fabricates a response.** No fallback mock data, no default `[]` that hides a
   failure, no "if the API fails, show a sample price". A failed request surfaces as an error state.
7. **`X-Correlation-Id`** is captured from responses and attached to any user-visible error, so support
   can trace it.
8. **Base URL** comes from `lib/config` (parsed from `NEXT_PUBLIC_API_BASE_URL`), never hardcoded in a
   module.

---

## 4. Shared response and error types

Mirror `docs/API.md` §2.8 and §3 exactly.

```ts
// types/api.ts  (provisional until generated from OpenAPI — see §13)

export type Decimal = string;   // "1234.56" — never parse to number for arithmetic

export interface Paginated<T> {
  items: T[];
  page: number;
  pageSize: number;
  total: number;
  hasNext: boolean;
}

export interface CursorPage<T> {
  items: T[];
  nextCursor: string | null;
  hasMore: boolean;
}

export type ApiErrorCode =
  | "VALIDATION_ERROR" | "UNKNOWN_QUERY_PARAMETER" | "INVALID_SORT_FIELD" | "INVALID_CURSOR"
  | "IDEMPOTENCY_KEY_REQUIRED" | "UNAUTHENTICATED" | "INVALID_CREDENTIALS" | "TOKEN_EXPIRED"
  | "FORBIDDEN" | "ACCOUNT_BLOCKED" | "ENTITLEMENT_REQUIRED" | "FEATURE_DISABLED"
  | "NOT_FOUND" | "METHOD_NOT_ALLOWED" | "CONFLICT" | "VERSION_CONFLICT"
  | "IDEMPOTENCY_KEY_REUSED" | "EMAIL_ALREADY_REGISTERED" | "ORDER_NOT_CANCELLABLE"
  | "POSITION_ALREADY_CLOSED" | "INSUFFICIENT_MARGIN" | "INSUFFICIENT_BALANCE"
  | "INVALID_QUANTITY" | "INVALID_PRICE" | "LEVERAGE_EXCEEDS_LIMIT" | "MARKET_CLOSED"
  | "MARKET_DATA_STALE" | "RATE_LIMITED" | "INTERNAL_ERROR" | "SERVICE_UNAVAILABLE"
  | "DEPENDENCY_TIMEOUT";

export interface ApiErrorBody {
  error: {
    code: ApiErrorCode;
    message: string;
    details?: Array<{ field?: string; issue: string; meta?: Record<string, unknown> }>;
    correlationId: string;
    retryable: boolean;
  };
}
```

Rules:

- The union is **closed**. Adding a code means adding it to `docs/API.md` §3.2 first.
- UI branches on `error.code`, never on `error.message` (messages may change).
- `details[].field` maps a validation failure to a form field; use it instead of re-implementing
  validation messages.
- Never display a raw error object, stack, or HTTP status text to a user.

---

## 5. Authentication state

**`PROPOSED — DECISION REQUIRED` (ADR-017).** The token transport is undecided. These rules hold
regardless of the final mechanism:

1. Auth state lives in `lib/auth/` and is exposed through a single hook/provider. Components do not read
   cookies or `localStorage` directly.
2. The source of truth for "who am I" is `GET /api/auth/me`. The UI caches it; it does not derive
   identity from a decoded token.
3. **Never store tokens in `localStorage`** in a form that survives logout. If the decided model uses
   memory + `HttpOnly` refresh cookie, the access token stays in memory only.
4. `401 UNAUTHENTICATED` / `TOKEN_EXPIRED` ⇒ attempt one refresh (if the model supports it) ⇒ on failure,
   clear state and redirect to login preserving the intended path.
5. Logout calls `POST /api/auth/logout` and then clears local state. Clearing the client is not logout.
6. `403 ACCOUNT_BLOCKED` is a distinct, first-class state: show "your account is blocked" with the
   support path — never a generic error and never a login redirect loop.
7. Auth state is never used to decide whether an action is *permitted* by the server. It only decides
   what to render.

---

## 6. Loading, empty, and error states

Every asynchronous surface has all three, explicitly designed. A bare spinner over a blank screen is not
a design.

| State | Requirement |
| --- | --- |
| **Loading** | Skeleton or placeholder matching the final layout; the page must not jump when data arrives. First load vs background refresh are visually distinct. |
| **Empty** | A real message that distinguishes "nothing exists yet" from "nothing matches your filters", plus the action that resolves it. |
| **Error** | What failed, whether it is retryable (`error.retryable`), a retry control when appropriate, and the `correlationId` in small text. |
| **Stale** | When data is known-stale (`stale: true` on prices), label it. Do not present stale prices as live. |
| **Partial** | If one section fails, the page still renders the rest — an error card in place of one panel, not a blank page. |

Rules:

- Never swallow an error to render an empty state. "No positions" and "we could not load your positions"
  are different facts.
- Never show `0.00` as a placeholder for missing data. Show `—`.
- Optimistic updates are allowed for **presentation** only (e.g. dialog closing). A financial result is
  never assumed — invalidate and refetch.
- Every mutation shows a pending state and disables double submission.

---

## 7. Route protection expectations

- Route protection is **UX**, not security. The backend enforces authorization on every request.
- `app/(dashboard)/*` requires an authenticated session; unauthenticated users are redirected to login
  with a return path.
- `app/admin/*` additionally requires the `admin` role **as reported by the backend**. A non-admin who
  navigates directly sees a clear "no permission" state — never a partially rendered admin page with
  empty tables.
- Client-side guards must not be the only barrier: admin pages must still handle `403` from every call,
  because role state can change while a session is open.
- Server components that fetch must not render sensitive data before the session is resolved.
- Deep links to protected routes survive login (return path preserved), and never leak the original
  query string into a third-party URL.

---

## 8. Admin UI structure

- Admin pages live under `frontend/app/admin/`, one route per screen in `docs/ADMIN.md` §7.
- Admin components live in `components/admin/`; admin data hooks in `features/` (or a dedicated
  `features/admin/` if it grows).
- Every admin screen uses only the endpoints listed in `docs/ADMIN.md` §7. Adding a screen means adding a
  row to that table **and** confirming the endpoint exists in `docs/API.md`.
- Admin mutations require a confirmation dialog that names the target, plus a mandatory reason field
  where the contract requires one.
- Admin tables always show: loading, empty, error, and pagination states. No "load everything" mode.
- The admin UI never recomputes a financial number. It displays what the API returned.

Full specification: [`../docs/ADMIN.md`](../docs/ADMIN.md).

---

## 9. Component conventions

- **Presentational components take props and render.** No fetching, no global state, no business rules.
- **Feature hooks own data.** `useOrders()`, `usePositions()`, `useMarketPrices()` — they call
  `lib/api`, handle loading/error, and return a typed result.
- **Server vs client components.** Default to server components for initial data; add `"use client"`
  only where interactivity or browser APIs are required. Do not mark a whole tree client-side for one
  button.
- **No `any`.** No `as unknown as T`. No non-null assertions on API data — validate or handle absence.
- **Naming.** `PascalCase` components, `useX` hooks, `camelCase` functions, files matching the exported
  component. Feature folders export through an `index.ts`.
- **Styling.** One approach, chosen by Person B and documented in `frontend/README.md`. No inline styles
  mixed with a styling system.
- **No `dangerouslySetInnerHTML`** for any user- or admin-supplied content.

---

## 10. Financial UI rules (non-negotiable)

1. **No trading, risk, balance, or PnL business logic in React components.** No computing PnL from entry
   and mark price, no computing margin, no computing liquidation price, no computing fees, no deciding
   whether an order is affordable. The backend returns these numbers; the UI formats them.
2. **Display-only derivation is fine.** Summing the rows currently on screen for a "this page" total is
   acceptable **if labelled as such**. A cross-page total requires a backend aggregate endpoint.
3. **Formatting is not calculation.** Decimal strings may be formatted for display (thousands
   separators, fixed decimals from `priceScale`/`quantityScale`). They must not be converted to
   floating-point for arithmetic.
4. **Never send a computed financial value to the backend** (no client-calculated PnL, margin, or fee).
   The backend rejects or ignores such values, and sending them implies they matter.
5. **UI state is never authoritative.** Balances, positions, and order status come from the server. A
   local optimistic value is a placeholder that must be reconciled, never trusted.
6. **No mock prices presented as real data.** If the market data endpoint fails, show an error. Do not
   render a hardcoded price, a random walk, or a "demo mode" that looks live. Test fixtures live in tests
   and are clearly named as fixtures.
7. **Undecided semantics must not be invented.** If `liquidationPrice` semantics depend on an open ADR,
   render the value with a "provisional" affordance or omit it — do not build a tooltip that states a
   policy nobody decided.

---

## 11. Testing conventions

| Level | Tool | Covers |
| --- | --- | --- |
| Unit | Vitest | Formatters, pure helpers, small components |
| Component | Vitest + Testing Library | Rendering, loading/empty/error states, user interaction, accessibility roles |
| API client | Vitest + fetch mock | Path/method/query construction, error normalization, idempotency-key reuse |
| Contract | Type check against generated types | Client cannot call an undocumented endpoint or use an unknown field |

Rules:

- Test **behavior and states**, not implementation details. Do not assert on internal state or class
  names used only for styling.
- Every data-driven component gets at least: loading, empty, error, and success tests.
- API client tests assert the exact URL, method, and body — a test that only asserts "fetch was called"
  proves nothing.
- Fixtures use fictional data (`"BTCUSDT-PERP"`, `"65432.10"`) and live in `tests/fixtures/`. They are
  never imported by production code.
- No snapshot tests over financial values without explicit assertions on the numbers.
- No `test.skip` left behind.

---

## 12. Accessibility

- Semantic HTML first. A clickable `div` is a bug; use `button`/`a`.
- Every interactive element is keyboard reachable and has a visible focus state.
- Every form control has a label (visible or `aria-label`), and validation errors are announced
  (`aria-describedby`, `role="alert"` where appropriate).
- Tables use real `table` semantics with headers; sortable columns expose `aria-sort`.
- Color is never the only carrier of meaning — PnL up/down must also have a sign or icon, because red/green
  alone fails for color-blind users. (Note: this project follows the Chinese market convention —
  **up = red, down = green** — and that must be consistent everywhere.)
- Live-updating prices must not spam screen readers: use `aria-live="off"` for continuously updating
  numbers and announce only meaningful changes.
- Dialogs trap focus, restore it on close, and close on `Escape`.
- Target WCAG 2.1 AA contrast for text.

---

## 13. Typed contract and OpenAPI

The authoritative contract is [`docs/API.md`](../docs/API.md). The machine-readable schema will be
generated from the backend once routes exist.

- **Today:** hand-write provisional types in `types/api.ts`, mirroring `docs/API.md`, with a header
  comment stating they are provisional and will be replaced by generated types.
- **Later:** generate `types/api.gen.ts` from `/api/openapi.json` (`openapi-typescript` or equivalent).
  Generated files are **never hand-edited** and carry a "do not edit" header.
- Hand-written types may not contradict `docs/API.md`. A contradiction is a bug in the types.
- **`/api/openapi.json` does not exist yet.** Do not build tooling that assumes it does, and do not ship
  a mock server that pretends the API exists.

---

## 14. What the frontend must never do

- Call an endpoint that is not in `docs/API.md`.
- Compute a financial number that the backend should own.
- Mock a production endpoint, or fabricate a successful response.
- Access a database, ORM, or backend module directly. There is no server-side SQL in this app.
- Store secrets. Every `NEXT_PUBLIC_*` value is public.
- Treat hidden UI as authorization.
- Weaken `strict` TypeScript settings to make a build pass.
- Modify `backend/`, `docs/`, or root configuration.
- Commit, push, or rewrite history without explicit instruction.

---

## 15. Frontend definition of done

- [ ] Every endpoint used is documented in `docs/API.md`.
- [ ] Types match the contract; money is `string` everywhere.
- [ ] No business logic in components; no client-side PnL/margin/fee math.
- [ ] Loading, empty, error, and stale states implemented for every async surface.
- [ ] Admin screens match `docs/ADMIN.md`, including confirmation and reason requirements.
- [ ] `403`/`401` handled on admin routes; no cached fallback.
- [ ] Accessibility: keyboard, labels, focus, no color-only meaning.
- [ ] Tests written and actually run; `npm run lint`, `npm run typecheck`, `npm run test` results
      reported honestly (including failures).
- [ ] Nothing committed or pushed without instruction.
- [ ] No files outside `frontend/` modified (or a proposal exists and was approved).
