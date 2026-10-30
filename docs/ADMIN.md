# Admin panel specification

**Status:** specification only. No admin UI, route, or endpoint exists. Every endpoint referenced here
is defined in [`API.md`](API.md); if a screen needs data that is not in that contract, the contract
must be extended by coordination — the UI may never invent an endpoint.

Audience: Person B (frontend owner) building `frontend/app/admin/`, Person A exposing the documented
endpoints.

---

## 1. Access control and operating principles

- **Backend-enforced.** Every `/api/admin/*` request carries the admin role check on the server.
  Hiding the admin nav, guarding routes client-side, or conditionally rendering buttons is UX only.
- An unauthenticated admin request gets `401`; an authenticated non-admin gets `403 ADMIN_REQUIRED`.
  The UI renders a plain "Not authorised" screen for `403` and does **not** retry.
- The admin surface never trusts client-side role state. It derives what to show from
  `GET /api/auth/me` **and** from the actual response codes of each request.
- **No fabricated data.** No mock statistics, no placeholder charts with invented numbers, no
  "demo mode". While endpoints are unimplemented, admin screens must show an explicit
  "Backend not implemented" state, not fake rows.
- **Read-only unless specified.** Admin can block/unblock users and toggle feature flags. Admin
  cannot cancel orders, close positions, edit ledger entries, or delete anything.
- **Every mutation is audited** (`admin_actions`) and requires an operator-supplied reason. Audit
  rows record actor, target, action, timestamp, outcome, and correlation id.
- **Redaction.** Admin views show identifiers and state, never passwords, tokens, secrets, full
  request bodies, or raw provider payloads. `ErrorRecord` is already redacted server-side; the UI
  must not attempt to "rehydrate" it from other sources.
- **Destructive confirmation.** Block/unblock and flag changes require an explicit confirmation
  dialog stating the target, the effect, and the reversal path (§11).

Admin routes (App Router, under `frontend/app/admin/`):

| Route | Screen | Primary endpoint(s) |
| --- | --- | --- |
| `/admin` | Overview / landing | `GET /api/admin/system/status`, `GET /api/admin/trades/stats` |
| `/admin/users` | Users list | `GET /api/admin/users` |
| `/admin/users/[userId]` | User detail | `GET /api/admin/users/{userId}`, block/unblock |
| `/admin/events` | Event feed | `GET /api/admin/events` |
| `/admin/orders` | Cross-user orders | `GET /api/admin/orders` |
| `/admin/positions` | Open positions | `GET /api/admin/positions` |
| `/admin/trades` | Executions and statistics | `GET /api/admin/trades`, `GET /api/admin/trades/stats` |
| `/admin/system` | System health and errors | `GET /api/admin/system/status`, `GET /api/admin/system/errors` |
| `/admin/feature-flags` | Feature flags | `GET /api/admin/feature-flags`, `PATCH /api/admin/feature-flags/{key}` |
| `/admin/audit` | Audit trail | `GET /api/admin/actions` |

Every list screen uses the shared cursor pagination contract (`API.md` §3): `limit` (default 50, max
200), opaque `cursor`, `{ data, pagination }` envelope, "Load more" or numbered-by-cursor navigation
that never fabricates page numbers the API cannot provide.

---

## 2. Users

### 2.1 Users list — `/admin/users`

**Data:** `GET /api/admin/users` (`AdminUserSummary[]`).

| Column | Source field | Notes |
| --- | --- | --- |
| User | `displayName`, `email`, `id` | Link to `/admin/users/[userId]`; id shown truncated with copy |
| Registered | `createdAt` | Date + time, UTC, with relative hint |
| Last activity | `lastActivityAt` | Definition per `API.md` §7.6 (**PROPOSED**: last authenticated activity) |
| Status | `status` | `ACTIVE`, `BLOCKED`, `SUSPENDED`; badge, not colour-only |
| Balance | `balance.collateralBalance`, `balance.reservedMargin`, `balance.equity` | Decimal strings rendered with the asset's display precision; `asOf` shown; `—` when `balance` is `null` |
| Open positions | `openPositionCount` | |
| Open orders | `openOrderCount` | |

**Filters (all server-side):**

- `q` — email or display name, ≥ 2 chars, debounced ~300 ms, trimmed.
- `status` — multi-select (`ACTIVE`, `BLOCKED`, `SUSPENDED`).
- `hasOpenPositions` — tri-state: any / with open positions / without.
- `registeredFrom`, `registeredTo` — date range, inclusive/exclusive per contract.
- Sort: fixed `createdAt` descending. The UI must not offer sorting the API does not support.

**Actions:** row → detail; block/unblock shortcuts only where status permits, with the same
confirmation as §2.2. No inline editing, no impersonation, no password reset.

**States:** loading skeleton rows; empty state ("No users match these filters" + clear filters);
error state with `requestId`; `403` ⇒ unauthorised screen; `429` ⇒ back off and show retry timing.

### 2.2 User detail — `/admin/users/[userId]`

**Data:** `GET /api/admin/users/{userId}` → `AdminUserSummary` + `positions` (open, ≤ 50) +
`recentOrders` (≤ 20). The UI labels partial lists as partial and links to filtered screens rather
than implying completeness.

Sections:

1. **Identity** — id, email, display name, status, registration date, last activity, roles.
2. **Financial snapshot** — `Balance` with `asOf` and `priceSource`; collateral, reserved margin,
   accrued unrealized PnL, equity, free margin. Labelled as a snapshot, not a stored balance.
3. **Open positions** — instrument, side, quantity, entry, mark, leverage, margin mode, unrealized
   PnL, liquidation price (or "not available"), `updatedAt`.
4. **Recent orders** — time, instrument, type, side, quantity, filled, status.
5. **Deep links** — `/admin/orders?userId=…`, `/admin/positions?userId=…`, `/admin/trades?userId=…`,
   `/admin/events?userId=…`, `/admin/audit?targetId=…`.

**Block user** (`POST /api/admin/users/{userId}/block`)

- Confirmation dialog must state: account will be blocked, active sessions revoked, login and trading
  prevented; **ledger, positions and subscription are unchanged**; reason is required (4–500 chars).
- Requires `Idempotency-Key` (generated per confirmation attempt, retained across retries of that
  same attempt).
- Success: refresh detail (status `BLOCKED`, `blockedAt`, `blockedReason`) and add an audit entry.
- `403 FORBIDDEN` (self-block / blocking an admin — **PROPOSED**): show the server message, no
  client-side guessing; do not retry.
- No optimistic update: the server is authoritative for status.

**Unblock user** (`POST /api/admin/users/{userId}/unblock`) — same flow. Dialog states that sessions
are **not** restored and the user must sign in again.

**Never provided by the panel:** password resets, email changes, role changes, balance adjustments,
position closing, direct ledger edits. Each would need its own documented endpoint, audit design, and
security review.

---

## 3. Events — `/admin/events`

**Data:** `GET /api/admin/events` → `EventRecord[]`.

Chronological feed, newest first by `sequence` (global consumption order). The screen must explain
the two orderings:

- `occurredAt` — when the business transition happened.
- `recordedAt` — when the row was persisted.
- `sequence` — global consumption order (gap-tolerant, not business order).
- `aggregateVersion` — authoritative per-aggregate order.

The UI displays `sequence`, `occurredAt`, `recordedAt`, `aggregateType/Id`, `aggregateVersion`,
`eventType`, `schemaVersion`, `userId`, `correlationId`, `causationId`, and `eventId`. It must not
claim that sequence order equals business causality; a caption states this explicitly.

**Filters:**

| Filter | Param | Notes |
| --- | --- | --- |
| Event type | `eventType` (repeatable) | Populated from observed values; free text allowed |
| User | `userId` | Exact id |
| Aggregate | `aggregateType`, `aggregateId` | |
| Correlation | `correlationId` | Groups a request's events |
| Event id | `eventId` | Exact-match search box (UUID) |
| Date range | `from`, `to` | Default last 24h; bounded window per contract |

**Detail panel:** event id, type, schema version, aggregate, versions, timestamps, correlation/
causation, and the payload rendered as pretty JSON. Decimal values are displayed as strings exactly
as received (never reformatted through a float). Payloads are read-only.

**Empty/error states:** "No events in this window" with the applied window restated; `400
VALIDATION_ERROR` surfaces field-level details; `INVALID_CURSOR` resets pagination with a message
rather than silently jumping.

Payload rendering safety: no `dangerouslySetInnerHTML`, no links constructed from payload strings,
copy-to-clipboard only.

---

## 4. Orders, positions, and trades

### 4.1 Orders — `/admin/orders`

**Data:** `GET /api/admin/orders` → `AdminOrder[]`.

Columns: created, user (email + link), instrument, type, side, position side, price/trigger, quantity,
filled quantity, average fill price, status, reduce-only, leverage, margin mode, rejection reason.

Filters: `userId`, `instrumentId`, `status` (multi), `type`, `from`/`to` on `createdAt`.
Sorted `createdAt` descending (fixed).

**Read-only.** No cancel, no modify, no delete. Admin intervention in trading state requires a
separate audited capability that does not exist in this contract.

### 4.2 Positions — `/admin/positions`

**Data:** `GET /api/admin/positions` → `AdminPosition[]` (default `status=OPEN`).

Columns: user, instrument, side, quantity, entry price, mark price, leverage, margin mode, isolated
margin, liquidation price, unrealized PnL, realized PnL, maintenance margin, opened/updated.

Filters: `status` (default `OPEN`), `userId`, `instrumentId`.
Display rules: mark price and unrealized PnL are point-in-time and must show server-side staleness
(if the response indicates stale market data) rather than a locally computed age. `liquidationPrice:
null` renders as "not available", never as `0`.

### 4.3 Trades — `/admin/trades`

**Data:** `GET /api/admin/trades` (execution history) and `GET /api/admin/trades/stats`
(aggregates).

Execution table columns: executed at, user, instrument, order id, side, price, quantity, notional,
fee + fee asset, liquidity role, realized PnL, position id.

Filters: `userId`, `instrumentId`, `orderId`, `from`/`to` on `executedAt`. Sorted newest first.

Fills are immutable: there is no edit or delete affordance anywhere.

### 4.4 Statistics

`TradeStats` for a required window (`from`/`to`; default last 24h, **PROPOSED**), optionally filtered
by `instrumentId`. Every tile states its definition and window:

| Statistic | Definition (must be displayed) |
| --- | --- |
| Total volume | Σ `notional` of fills with `executedAt` in `[from, to)` |
| Total fills | Count of fills in the window |
| Total fees | Σ `fee` of fills in the window |
| Active users | Distinct users with ≥ 1 fill in the window |
| Open positions | Point-in-time count of positions with status `OPEN` (not windowed) |
| Open orders | Point-in-time count of orders in non-terminal status (not windowed) |

No trend arrows, deltas, or comparisons unless the API returns the comparison data. The UI must not
compute a "vs previous period" figure client-side from a single window.

---

## 5. System health — `/admin/system`

### 5.1 Status

**Data:** `GET /api/admin/system/status` → `SystemStatus`.

Tiles:

- **Database** — `status` (`OK`/`DEGRADED`/`DOWN`) and `latencyMs`; if `DOWN`, the endpoint itself may
  fail — the screen must render a clear failure state, not an empty tile.
- **Market data** — `status`, `provider` (identifier only), `lastUpdateAt`, `stalenessSeconds`
  measured **server-side**; red when beyond the documented threshold (threshold comes from the API,
  not a hardcoded client constant).
- **Trading** — `tradingEnabled` kill-switch state, labelled read-only here (no kill-switch mutation
  endpoint exists in this contract).
- **Build** — `appVersion`, `serverTime`, `uptimeSeconds`.

Auto-refresh is polling only (ADR-0021, **PROPOSED**); interval is explicit in the UI and stops when
the tab is hidden. No WebSocket assumption.

### 5.2 Error log

**Data:** `GET /api/admin/system/errors` → `ErrorRecord[]`.

Columns: occurred at, severity, message (redacted), error code, request id, correlation id, source.
Filters: `severity` (multi), `from`/`to`, `requestId`, `correlationId`. Sorted `occurredAt` desc.

- Severity badges are text + icon, not colour alone.
- Messages are rendered as plain text; metadata as read-only JSON.
- The UI never attempts to reconstruct redacted values, and never offers a "download raw logs"
  action.
- Copying a `requestId`/`correlationId` is supported for support hand-off.

---

## 6. Feature flags — `/admin/feature-flags`

**Data:** `GET /api/admin/feature-flags` → `FeatureFlag[]` (bounded set, no pagination loop).

Columns: key, description, effective `enabled`, `defaultEnabled` (safe default), `updatedAt`,
`updatedBy`.

**Toggle** (`PATCH /api/admin/feature-flags/{key}`)

- Request `{ enabled, reason }`; reason required (4–500 chars). `Idempotency-Key` required.
- Confirmation restates the key, the previous value, the new value, and the blast radius ("affects all
  users' availability of this capability"), plus a note that a missing row falls back to
  `defaultEnabled`.
- Success: refresh the row from the response and surface the audit entry; no optimistic toggling.
- Errors: `404 NOT_FOUND` (unknown key), `409 IDEMPOTENCY_KEY_REUSED`, `403 ADMIN_REQUIRED`, `400`
  validation details.
- The panel must clearly separate **feature flags** from **subscription entitlements** and **account
  status**. Toggling a flag does not grant a plan, and blocking a user does not change a flag.

---

## 7. Audit trail — `/admin/audit`

**Data:** `GET /api/admin/actions` → `AdminAction[]`.

Show actor (`actorEmail`, `actorUserId`), action key, target (`targetType`/`targetId`), outcome
(`SUCCESS`, `FAILURE`, `DENIED`), reason, `correlationId`, `occurredAt`, `recordedAt`. Filters:
`actorUserId`, `targetType`, `targetId`, `action` (multi), `outcome` (multi), `correlationId`,
`from`/`to`.

- Failed and denied attempts are included by default; the trail is evidence, not a success feed.
- The screen must state that records are append-only and cannot be edited or removed from the panel.
- Rationale for reason text being mandatory on mutations is displayed in the dialog, not only in docs.

---

## 8. Cross-cutting UI requirements

### Loading, empty, error, unauthorized

Every screen implements five states explicitly: loading (skeleton, not a spinner that hides layout),
empty (with the applied filters restated and a reset action), error (`message`, `code`, `requestId`,
retry), unauthorized (`401` ⇒ sign-in redirect; `403 ADMIN_REQUIRED` ⇒ not-authorised screen), and
partial/truncated (see §2.2). No screen may render `0` or an empty table as a substitute for an error.

### Data handling

- Decimal strings are parsed into a decimal type for formatting only; never into `number` for display
  arithmetic, and never used for client-side financial calculation.
- No client-side computation of PnL, equity, margin, liquidation price, or fee totals; display what
  the API returns. Summing a visible page for a "total" is forbidden — it would contradict
  `TradeStats`.
- Timestamps render in UTC by default with an explicit label; local-time display is a user preference
  that must not affect any server-side decision.
- Any list that is paginated is labelled as such; no "showing all results" claim.

### Security

- Admin tokens follow the same client rules as user tokens (`SECURITY.md`); no admin token in
  `localStorage`.
- No admin secret, service key, or privileged credential is ever shipped to the browser.
- Admin pages must not embed user-provided HTML, nor build URLs from untrusted strings.
- Confirmation dialogs are keyboard-operable and cannot be dismissed into a successful state.

### Accessibility

- Semantic tables with `<caption>`/scope; sortable/filter controls labelled.
- Status and severity conveyed by text, not colour alone (WCAG 2.1 AA contrast minimum).
- Focus trapping and restoration for dialogs; `aria-live` for async result announcements.
- No keyboard traps in detail drawers; escape closes them.

### Performance

- Server-side filtering/pagination only; the client never fetches "all" to filter locally.
- Request de-duplication and cancellation on filter change; no unbounded polling of expensive
  aggregates (`/trades/stats` refreshes on demand or on a documented interval).

---

## 9. API dependency matrix

| Screen / capability | Endpoint | Method | Role | Idempotency | Audited |
| --- | --- | --- | --- | --- | --- |
| Admin access | `GET /api/auth/me` | GET | Admin (info) | — | — |
| Users list | `GET /api/admin/users` | GET | Admin | — | Sensitive read |
| User detail | `GET /api/admin/users/{userId}` | GET | Admin | — | Sensitive read |
| Block user | `POST /api/admin/users/{userId}/block` | POST | Admin | Required | Yes |
| Unblock user | `POST /api/admin/users/{userId}/unblock` | POST | Admin | Required | Yes |
| Event feed | `GET /api/admin/events` | GET | Admin | — | Sensitive read |
| Orders | `GET /api/admin/orders` | GET | Admin | — | — |
| Positions | `GET /api/admin/positions` | GET | Admin | — | — |
| Executions | `GET /api/admin/trades` | GET | Admin | — | — |
| Statistics | `GET /api/admin/trades/stats` | GET | Admin | — | — |
| System status | `GET /api/admin/system/status` | GET | Admin | — | — |
| Error log | `GET /api/admin/system/errors` | GET | Admin | — | — |
| Flags list | `GET /api/admin/feature-flags` | GET | Admin | — | — |
| Flag toggle | `PATCH /api/admin/feature-flags/{key}` | PATCH | Admin | Required | Yes |
| Audit trail | `GET /api/admin/actions` | GET | Admin | — | — |

Any new admin screen requires: an endpoint in `docs/API.md`, a role/idempotency/audit decision, and a
frontend change request. Screens must never be built against an undocumented route.

---

## 10. Explicit non-goals for this phase

No admin authentication screen, no impersonation, no "login as user", no balance editing, no manual
trade execution, no order cancellation, no liquidation trigger, no data export, no user deletion, no
role management UI, no billing controls. Each is either out of scope for a paper-trading simulator or
requires its own documented endpoint, audit design, and security review.

---

## 11. Confirmation and error-copy requirements

Sensitive actions use a blocking dialog that states: **who** is affected, **what** changes, **what
does not** change, whether it is reversible and how, and requires a reason string. Buttons read
"Block user", "Unblock user", "Disable flag" — not "OK".

Error copy comes from the API (`error.message` + `error.code` + `error.requestId`). The UI may add
guidance but must not rewrite a denial into a success-looking state, and must not expose internal
detail the server withheld.

Examples (fictional):

- `USER_BLOCKED_CONFIRMATION`: "Block **trader@example.com**? Active sessions end immediately: the
  user cannot sign in or trade. Balances, positions, ledger history and subscription are unchanged.
  Reversible via Unblock."
- `FLAG_DISABLE_CONFIRMATION`: "Disable `orders.advanced_types` for all users? The change is
  effective on the next request and is recorded in the audit trail."

---

## 12. Current status

Nothing in this document is implemented. There are no admin routes, components, API clients, or
endpoints. When implementation begins, each screen ships with its loading/empty/error/unauthorized
states and tests for the 401/403 paths before any data rendering is considered complete.
