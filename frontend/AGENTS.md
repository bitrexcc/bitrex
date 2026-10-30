# frontend/AGENTS.md — frontend workspace rules

**Owner: Person B.** Only Person B's agent may create, modify, or delete files under `frontend/`.

Read first: [`../AGENTS.md`](../AGENTS.md), [`../docs/API.md`](../docs/API.md),
[`../docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md), then [`../docs/ADMIN.md`](../docs/ADMIN.md) for
admin work and [`../docs/SECURITY.md`](../docs/SECURITY.md) for auth handling.

You may **read** `backend/`, root files, and `docs/`, but you may not write to them. Shared changes
follow `../AGENTS.md` §3 and are requested through `change-requests/` here.

---

## 1. Scope

You build the presentation layer for a paper-trading simulator: authentication screens, market view,
account/ledger, order entry, positions, trade history, subscription/entitlement surfaces, and the
admin panel specified in `docs/ADMIN.md`.

You do **not** implement trading, risk, margin, fee, PnL, liquidation, or balance logic. The backend
computes all of it; the frontend displays it.

---

## 2. Structure and responsibilities

| Path | Responsibility |
| --- | --- |
| `app/` | Routing, layouts, route-level data loading and error/loading boundaries only |
| `app/(auth)/` | Sign-in / registration routes |
| `app/(dashboard)/` | Authenticated application routes |
| `app/admin/` | Admin routes; must mirror `docs/ADMIN.md` |
| `components/ui/` | Presentational primitives (buttons, inputs, tables, dialogs), no data fetching |
| `components/layout/` | Shells, navigation, page chrome |
| `components/trading/` | Trading widgets; render props/data only |
| `components/admin/` | Admin widgets |
| `features/<domain>/` | Feature modules: hooks, view models, feature-specific components, orchestration |
| `lib/api/` | API clients, error normalisation, pagination helpers |
| `lib/auth/` | Session state, token refresh orchestration, route guards (UX only) |
| `lib/config/` | Public runtime configuration and environment parsing |
| `types/` | Wire types: envelopes now; resource types generated from OpenAPI later |
| `tests/` | Unit/component tests |

Rules:

- Pages compose; they do not contain business logic or large inline data transforms.
- Client components are opt-in (`"use client"`); prefer server components unless interactivity
  requires otherwise. Never move financial computation into either.
- Cross-feature imports go through the feature's public module, not internal files.
- Do not create a parallel `frontend/src/` tree; `app/` lives at the workspace root as Next expects.

---

## 3. API client conventions

- Base URL comes from `NEXT_PUBLIC_API_BASE_URL` via `lib/config/`. No hardcoded hosts.
- One module per API group in `lib/api/` (`auth.ts`, `market.ts`, `account.ts`, `orders.ts`,
  `positions.ts`, `trades.ts`, `subscriptions.ts`, `admin.ts`), each calling only documented paths
  from `docs/API.md`.
- Every request sends `Accept: application/json`; mutations send `Content-Type: application/json`
  and, where the contract requires it, an `Idempotency-Key` generated once per user intent (kept
  stable across retries of that intent).
- Auth endpoints use `credentials: "include"` for the refresh cookie; all other calls send the
  bearer token from in-memory state.
- Errors are normalised into a single `ApiError` shape carrying `status`, `code`, `message`,
  `details`, and `requestId`. UI branches on `code`, never string-matches `message`.
- Never treat a network failure as success, never retry non-idempotent requests blindly, never
  swallow a `401`/`403`.
- Collections use the `{ data, pagination }` envelope; "load more" follows `nextCursor` and stops
  when it is `null`. Never fabricate page numbers.
- Decimal strings stay strings end to end; formatting helpers may only add separators/precision.
- No mock production endpoints and no fabricated responses outside clearly-labelled test fixtures.

---

## 4. Types and the contract

- `docs/API.md` is authoritative. Do not invent fields, statuses, or error codes.
- `types/api.ts` holds the shared envelopes; `types/contract.ts` is the typed projection of
  `docs/API.md` §7 used while the backend has no OpenAPI document. Generate resource types from that
  document into `types/api/` once routes exist (ADR-0025) and delete the hand-written projection.
  Until then, every field in the projection must trace to a documented schema; never invent one —
  raise a change request instead.
- Enum handling: render unknown values neutrally ("Unknown") instead of crashing; never assume a
  closed set.
- Nullability is meaningful: `null` is "not applicable/unknown", never "zero".

---

## 5. Authentication state

- Access token in memory only (never `localStorage`/`sessionStorage`). Refresh cookie is
  `HttpOnly` and invisible to JS.
- On load: attempt `POST /api/auth/refresh` once; success ⇒ fetch `GET /api/auth/me`; failure ⇒
  unauthenticated state. Do not loop on failed refresh.
- A single refresh coordinator (one in-flight refresh, queued retries) avoids token stampedes.
- `401 TOKEN_EXPIRED` ⇒ refresh once, replay the original request once; still failing ⇒ sign out.
- `403 ACCOUNT_BLOCKED` ⇒ dedicated screen; do not retry, do not clear history.
- Sign-out calls `POST /api/auth/logout`, then clears in-memory state and cached data.
- Auth state is a UX concern. Server enforcement is the only enforcement.

---

## 6. Route protection expectations

- Unauthenticated users are redirected from `(dashboard)` and `admin` routes to sign-in, preserving
  the intended destination.
- Users without the admin role see a not-authorised screen for `app/admin/*`; the API still enforces
  the role and a `403` must be handled, not hidden.
- Guards must not flash protected content before the session resolves; render an explicit
  pending/skeleton state.
- Never trust a role from a cached token or client storage — derive it from server responses.

---

## 7. Data, loading, and error states

Every data view implements: loading (skeleton preserving layout), empty (with applied filters
restated and a reset action), error (message, `code`, `requestId`, retry), partial/truncated (when a
list is paginated or capped), unauthorised, and stale (when the API marks data stale).

- Never render `0` or an empty table instead of an error.
- Never sum a visible page and present it as a total; use the documented aggregate endpoints.
- Market prices must display the server's `isStale`/timestamps; never compute freshness from the
  client clock.
- Optimistic updates are allowed only for non-financial UI toggles, and must roll back on failure.
  Financial state is only updated from server responses.

---

## 8. Admin UI

- Structure and behaviour follow `docs/ADMIN.md`; each screen lists the exact endpoints it may call.
- Admin actions require explicit confirmation with target, effect, reversibility, and a reason;
  mutations send `Idempotency-Key`.
- Admin views are read-only unless the contract defines a mutation. No balance edits, no order
  cancellation, no impersonation, no ledger edits.
- Redacted data stays redacted: never attempt to reconstruct secrets, tokens, or raw payloads.
- Audit-relevant results (block, flag change) are surfaced with their outcome and correlation id.

---

## 9. Components, styling, and testing

- Presentational components are pure and prop-driven; data fetching lives in feature modules or
  route boundaries.
- Accessibility is part of "done": semantic HTML, labelled form controls, visible focus, keyboard
  operability, dialogs with focus trap/restore, `aria-live` for async results, text (not colour alone)
  for status, WCAG AA contrast.
- Tests (Vitest + Testing Library) cover: component behaviour, API client request/response mapping,
  loading/empty/error states, auth/admin presentation, and contract compatibility of the client with
  the documented shapes.
- Test fixtures must be clearly labelled, hand-written, and must not be imported by production code.
- No test that asserts nothing; no snapshot-only coverage for behaviour; no `passWithNoTests`.

---

## 10. Prohibited

- Financial arithmetic or "sanity" recomputation of PnL, margin, equity, fees, liquidation price, or
  leverage.
- Direct database access, database credentials, or server-side secrets in the browser.
- Calling undocumented endpoints or inventing response fields.
- Mocking a successful API response in production code paths.
- Shipping admin or session secrets in `NEXT_PUBLIC_*`.
- Persisting tokens in web storage.
- Editing `backend/`, `docs/`, or root configuration.

---

## 11. Commands

All of the following run against the implemented frontend:

```bash
npm ci
npx tsc --noEmit        # strict type-check
npm run lint            # ESLint
npm run format:check    # Prettier (Markdown excluded)
npm run test            # Vitest + Testing Library
npm run build           # Next.js production build
npm run dev             # dev server; demo data mode by default
```

Demo mode (`NEXT_PUBLIC_DATA_MODE=mock`) is development-only unless a production build also sets
`NEXT_PUBLIC_ALLOW_MOCK=true`; a production build otherwise refuses demo data. API mode never falls
back to fixtures. Report the real result of every check; do not add placeholders to make one pass.

---

## 12. Definition of done for a frontend change

1. Uses only documented endpoints and fields, with types matching the contract.
2. Loading, empty, error, stale, and unauthorized states implemented.
3. No financial logic; decimal strings preserved.
4. Accessibility checks: semantics, focus, labels, contrast, keyboard.
5. Tests added and actually run, with real output reported.
6. No secrets, no fabricated data, no `any` in wire-facing code.
7. Contract gaps raised as a change request instead of guessed.
