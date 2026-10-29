# Admin Panel Specification

**Status: PROPOSED — nothing here is implemented.** This document specifies the admin panel's screens,
behavior, and the exact API endpoints each screen uses.

**Binding rule:** every admin screen uses only endpoints documented in [`API.md`](API.md). If a screen
needs data that no documented endpoint provides, the endpoint is added to `API.md` **first**, reviewed,
and only then used. Inventing an endpoint in the frontend — or a route that exists only in the admin UI —
is a contract violation (`AGENTS.md` §1.3).

Admin UI lives under `frontend/app/admin/`. It is presentation only: **the backend enforces the admin
role on every `/api/admin/*` request**, regardless of what the UI renders (`SECURITY.md` §2).

---

## 1. Access model

| Concern | Rule |
| --- | --- |
| Who sees the admin UI | Users holding the `admin` role. The UI hides navigation for others, but that hiding is cosmetic. |
| Who can call admin endpoints | The backend checks the `admin` role as a FastAPI dependency on every route and fails closed (`403 FORBIDDEN` / `401 UNAUTHENTICATED`). |
| Role provisioning | `DECISION REQUIRED` (ADR-022). No endpoint is implemented for it. |
| Session expiry | An expired admin session redirects to login; it never silently degrades to a read-only mode that still shows data. |
| Data scope | Admins can see all users' simulated data. There is no real money and no real PII beyond email — but email is still personal data and is shown only in admin views, never logged. |

### 1.1 Shared admin layout

- Persistent left navigation: **Users**, **Events**, **Orders**, **Positions**, **Trades**, **System**,
  **Flags**, **Audit**.
- Every screen shows the acting admin's identity and a "signed in as" indicator.
- Every destructive or sensitive action requires an explicit confirmation dialog that names the target
  and requires a reason (see §6).
- Every table has: loading state, empty state ("No events match these filters"), and error state with
  the `correlationId` visible for support.

---

## 2. Users

### 2.1 User list — `/admin/users`

**Endpoint:** `GET /api/admin/users`

| UI element | API parameter / field |
| --- | --- |
| Search box (email or display name) | `q` |
| Status filter (All / Active / Blocked) | `status` |
| Plan filter | `planId` |
| Registration date range | `createdFrom`, `createdTo` |
| Pagination | `page`, `pageSize` (default 20, max 100) |
| Sort (newest first by default) | `sort=-createdAt` |

**Columns**

| Column | Source field | Notes |
| --- | --- | --- |
| Email | `email` | Primary identifier; not truncated to the point of being unusable |
| Display name | `displayName` | |
| Status | `status` | Badge: active / blocked |
| Plan | `planId` | |
| Virtual balance | `walletBalance` | Decimal string; format for display only, never re-compute |
| Equity | `equity` | Includes unrealized PnL — labelled distinctly from balance |
| Open positions | `openPositionsCount` | |
| Registered | `createdAt` | |
| Last activity | `lastActivityAt` | "Never" if null |

**Behavior**

- Search is debounced (≥ 300 ms) and cancels in-flight requests.
- Changing a filter resets to page 1.
- A row click opens the user detail screen.
- Empty state distinguishes "no users yet" from "no matches for these filters".

### 2.2 User detail — `/admin/users/[userId]`

**Endpoints:** `GET /api/admin/users/{userId}`, plus `GET /api/admin/orders?userId=…`,
`GET /api/admin/positions?userId=…`, and `GET /api/account/ledger` is **not** usable here (it is
self-scoped) — recent ledger entries come from the user detail payload itself.

**Sections**

1. **Identity** — `userId`, `email`, `displayName`, `createdAt`, `lastActivityAt`, `emailVerified`.
2. **Status** — `status`, `blockedAt`, `blockedReason`, `blockedBy`. Blocked accounts show the reason and
   actor prominently.
3. **Roles & plan** — `roles`, `planId`. Role display is read-only until ADR-022 is resolved.
4. **Balances** — `walletBalance`, `available`, `reservedMargin`, `equity`, `unrealizedPnl`, each
   labelled with its exact meaning. **Do not** show a single unqualified "balance".
5. **Open positions** — summary rows (symbol, side, quantity, entry, mark, unrealized PnL, liquidation
   price). Link to `/admin/positions?userId=…`.
6. **Recent orders** — last 10, with status and timestamps.
7. **Recent ledger entries** — last 10, with `entryType`, `direction`, `amount`, `postedAt`,
   `referenceType`/`referenceId`.
8. **Actions** — Block / Unblock (§2.3, §2.4).

**Rules**

- Balances and PnL are displayed from the API verbatim. The admin UI must never recompute PnL, margin, or
  equity — a discrepancy between UI math and backend math is exactly the kind of bug this rule prevents.
- Ledger entries are read-only. There is no "edit balance" control anywhere in the panel, by design.

### 2.3 Block user — `/admin/users/[userId]` → Block action

**Endpoint:** `POST /api/admin/users/{userId}/block`
**Headers:** `Idempotency-Key` (generated when the dialog opens; reused on retry)

**Flow**

1. Admin clicks **Block**.
2. Confirmation dialog states, in plain language:
   - the target's email,
   - what blocking does: the account can no longer authenticate or trade,
   - what it does **not** do: it does not close positions, does not delete data, and is reversible,
   - whether open orders are cancelled — **`DECISION REQUIRED`** (`SECURITY.md` §10). Until decided, the
     dialog must not promise either behavior.
3. A **reason** field is mandatory (5–500 chars). The submit button stays disabled until it is filled.
4. On submit: loading state, then success toast or an inline error using the API's `error.code`.
5. On success, refresh the user record; do not optimistically flip the badge.

**Error handling**

| Code | UI behavior |
| --- | --- |
| `404 NOT_FOUND` | "User not found" and return to the list |
| `403 FORBIDDEN` | "You do not have permission" — do not retry |
| `409 CONFLICT` | Refetch; if already blocked, show current state rather than an error |
| `400 IDEMPOTENCY_KEY_REQUIRED` | Programming error — surface the `correlationId`, do not auto-retry |
| `429 RATE_LIMITED` | Disable the button for `Retry-After` seconds |

### 2.4 Unblock user

**Endpoint:** `POST /api/admin/users/{userId}/unblock`
Same flow; the reason is required and recorded. Confirmation text notes that the account regains access
immediately.

### 2.5 Not in scope for users

- No password reset, no email change, no impersonation ("log in as user"), no balance editing.
- If any of these become requirements, they need an endpoint in `API.md` and an ADR — impersonation in
  particular is a serious security decision, not a convenience feature.

---

## 3. Events

### 3.1 Event feed — `/admin/events`

**Endpoint:** `GET /api/admin/events` (cursor pagination)

| UI element | API parameter |
| --- | --- |
| Event type filter (multi-select) | `eventType` (repeated) |
| User filter | `userId` |
| Aggregate type / id | `aggregateType`, `aggregateId` |
| Correlation ID search | `correlationId` |
| Exact event ID lookup | `eventId` |
| Date range | `from`, `to` (filters on `occurredAt`) |
| Order (newest/oldest) | `order=desc` (default) / `asc` |
| Page size | `limit` (default 50, max 200) |
| Next page | `cursor` from `nextCursor` |

**Columns**

| Column | Field | Notes |
| --- | --- | --- |
| Event ID | `eventId` | Monospace, copyable |
| Type | `eventType` | Badge, color by aggregate |
| Version | `eventVersion` | Shown so a reader knows which payload shape to expect |
| Aggregate | `aggregateType` + `aggregateId` | Links to the order/position if applicable |
| User | `userId` | Link to user detail |
| Occurred | `occurredAt` | **Business time** |
| Recorded | `recordedAt` | **Persistence time** |
| Sequence | `sequence` | Insertion order |
| Correlation | `correlationId` | Copyable; drives "show everything in this request" |

**Ordering — must be explicit in the UI.** `sequence` is persistence order, not causal order across
concurrent activity. The table header reads "Sequence (insertion order)" and a tooltip explains that
`occurredAt` may not increase monotonically. **The UI must not present the feed as "what happened in
order" without that qualification.**

### 3.2 Event detail — drawer or `/admin/events/[eventId]`

**Endpoint:** `GET /api/admin/events?eventId=…` (exact lookup)

**Displays**

- Full envelope: `eventId`, `eventType`, `eventVersion`, `aggregateType`, `aggregateId`, `userId`,
  `sequence`, `occurredAt`, `recordedAt`, `correlationId`, `causationId`.
- `payload` rendered as formatted JSON, read-only, with the version labelled. No schema editing.
- **Related events** — same `correlationId`, via `GET /api/admin/events?correlationId=…`. This is the
  most useful debugging view in the panel.
- **Caused by** — if `causationId` is set, a link that looks up that event.
- **Redaction** — payloads are displayed as stored. Payloads must never contain secrets
  (`ARCHITECTURE.md` §5); if one does, that is a bug to fix at the producer, not to hide in the UI.

### 3.3 Event feed rules

- Events are **immutable**. There is no edit, delete, or re-run control. Not even a disabled one.
- No "replay from here" button in v1. Replay is an operational tool with documented limits
  (`ARCHITECTURE.md` §5.5), not a UI action; a half-implemented replay button would imply guarantees the
  system does not make.
- Infinite scroll or explicit "Load more" using `nextCursor`; never offset pagination here, because the
  feed is append-heavy and rows would shift under the reader.

---

## 4. Orders, positions, and trades

### 4.1 Cross-user orders — `/admin/orders`

**Endpoint:** `GET /api/admin/orders`

| UI element | API parameter |
| --- | --- |
| User filter | `userId` |
| Symbol | `symbol` |
| Status (multi) | `status` |
| Side | `side` |
| Order type | `orderType` |
| Date range | `from`, `to` |
| Pagination / sort | `page`, `pageSize`, `sort` |

**Columns:** `orderId`, user (`userEmail`, links to detail), `symbol`, `side`, `positionSide`,
`orderType`, `status`, `quantity`, `filledQuantity`, `price`, `averageFillPrice`, `createdAt`,
`closedAt`.

**Rules**

- Read-only. **No cancel-on-behalf-of-user control in v1.** If it is ever added, it needs an endpoint,
  an ADR, and an audit record — an admin silently cancelling a user's order is a serious action.
- Order status badges use the documented enum (`API.md` §8.1); no invented states like "pending
  cancel".

### 4.2 Open positions — `/admin/positions`

**Endpoint:** `GET /api/admin/positions` (`status=open` default)

| UI element | API parameter |
| --- | --- |
| User filter | `userId` |
| Symbol | `symbol` |
| Status (open/closed) | `status` |
| Side | `side` |
| Pagination | `page`, `pageSize` |

**Columns:** `positionId`, user, `symbol`, `positionSide`, `quantity`, `entryPrice`, `markPrice`,
`leverage`, `marginMode`, `initialMargin`, `maintenanceMargin`, `unrealizedPnl`, `liquidationPrice`,
`openedAt`.

**Rules**

- `unrealizedPnl` is computed server-side at request time. The UI does not recompute it and does not
  poll-and-extrapolate between refreshes.
- A summary bar shows total open positions and total notional for the current filter — computed by the
  client **only** by summing displayed rows, and labelled as "this page", not "all positions". A
  cross-page total requires an aggregate endpoint, which does not exist; do not fake it.

### 4.3 Trades and aggregate statistics — `/admin/trades`

**Endpoints:** `GET /api/admin/trades/stats` (aggregates), and per-user/per-order drill-down via
`GET /api/admin/orders?userId=…` → order detail → trades are returned in the order payload context.

> There is currently **no cross-user trade list endpoint** — only the aggregate stats endpoint above.
> If a raw cross-user trade list is required, it must be added to `API.md` first. The stats endpoint is
> not a substitute for a list, and the frontend must not derive a "trade list" by calling a per-user
> endpoint in a loop.

**Stats screen**

| UI element | API parameter |
| --- | --- |
| Date range (required) | `from`, `to` |
| Symbol filter | `symbol` |
| Granularity | `granularity=hour\|day` |

**Displayed totals:** `tradeCount`, `volumeNotional`, `feesCollected`, `realizedPnl`, `activeUsers`,
`liquidationCount`.
**Series:** a chart over `series[]` buckets (`bucketStart`, `tradeCount`, `volumeNotional`,
`activeUsers`).

**Every statistic must display its definition.** The endpoint returns a `definitions` object; the UI
renders each label with a tooltip containing the exact definition. Definitions (binding, from
`API.md` §10.8):

| Statistic | Definition | Window |
| --- | --- | --- |
| `tradeCount` | Number of executed trades | Selected `from`–`to`, half-open `[from, to)` |
| `volumeNotional` | `Σ trade.price × trade.quantity` over executed trades | Same window |
| `feesCollected` | `Σ trade.fee` over executed trades | Same window |
| `realizedPnl` | `Σ trade.realizedPnl` (user side); excludes unrealized PnL | Same window |
| `activeUsers` | Distinct users with ≥ 1 executed trade | Same window |
| `liquidationCount` | Number of `position.liquidated` events | Same window |

**Window rule:** `[from, to)` — half-open, documented in the UI, because a closed interval double-counts
boundary trades in adjacent windows.

**Rules**

- The UI never recomputes a total from the series; it displays `totals` as returned.
- Empty windows show "No trading activity in this period", not zeros presented as data.
- A `400 VALIDATION_ERROR` for a missing window is surfaced as a form error, not a toast.

### 4.4 Terminology in the UI (binding)

| Term | Meaning | Never confuse with |
| --- | --- | --- |
| Order | An instruction to trade | A fill |
| Trade / Fill | An execution | An order |
| Position | Resulting exposure | An order or a trade |

Column headers and labels use these words precisely. "Trades" must not be labelled "orders" anywhere.

---

## 5. System health

### 5.1 Health overview — `/admin/system`

**Endpoint:** `GET /api/admin/system/status` (polled every 15 s while the page is open)

**Displays**

| Section | Fields |
| --- | --- |
| Overall | `status` (ok / degraded / down), `checkedAt` |
| Components | `components[]` — `name`, `status`, `latencyMs`, `message` |
| Market data | `marketData.provider`, `connected`, `lastUpdateAt`, `staleInstruments` |
| Build | `build.version`, `build.commit` |

**Rules**

- Component `message` values are operator-facing and must contain no secrets or connection strings.
  The UI renders them as plain text, never as HTML.
- Market data staleness is shown as an explicit age ("last update 12 s ago"), not just a green dot.
- A `503` from the health endpoint itself is displayed as "health check unavailable" — the UI must not
  crash into a blank page when the backend is down.

### 5.2 Error log — `/admin/system/errors`

**Endpoint:** `GET /api/admin/system/errors` (cursor pagination)

| UI element | API parameter |
| --- | --- |
| Severity filter | `severity` (repeated) |
| Date range | `from`, `to` |
| Correlation ID | `correlationId` |
| Pagination | `limit`, `cursor` |

**Columns:** `occurredAt`, `severity`, `code`, `message`, `requestPath`, `userId`, `correlationId`.

**Detail view:** `redactedContext` as formatted JSON.

**Redaction rules (mandatory)**

- The API returns only `redactedContext`; stack traces are **not** returned over HTTP and the UI has no
  control to fetch them.
- The UI must not display raw request bodies, `Authorization` headers, cookies, tokens, passwords, or
  connection strings — because the API does not send them. If such a value ever appears, it is a backend
  bug; report it, do not render it.
- Correlation IDs are copyable so a developer can find the full server-side record.

---

## 6. Security and auditing

### 6.1 Backend-enforced authorization

- Every admin screen's data comes from `/api/admin/*`, which requires the `admin` role server-side.
- Hiding a nav item, a route, or a button is **not** authorization and must never be the only control.
- The frontend must handle `403 FORBIDDEN` on any admin call by showing a clear "no permission" state —
  never by falling back to cached data.
- `401 UNAUTHENTICATED` triggers a redirect to login, preserving the intended destination.

### 6.2 Admin audit log — `/admin/audit`

**Endpoint:** `GET /api/admin/actions` (cursor pagination)

| UI element | API parameter |
| --- | --- |
| Actor | `actorId` |
| Target type / id | `targetType`, `targetId` |
| Action | `action` |
| Outcome | `outcome` (success / failure) |
| Date range | `from`, `to` |
| Correlation ID | `correlationId` |
| Pagination | `limit`, `cursor` |

**Columns:** `occurredAt`, `actorEmail`, `action`, `targetType`, `targetId`, `outcome`, `reason`,
`correlationId`.

**Required fields on every audited action** (the record is useless without all of them):

| Field | Meaning |
| --- | --- |
| Actor | Who performed it (`actorId`, `actorEmail`) |
| Target | What was acted on (`targetType`, `targetId`) |
| Action | What was done (`action`, e.g. `user.blocked`) |
| Timestamp | When (`occurredAt`) |
| Outcome | `success` / `failure` |
| Correlation ID | Which request, for tracing |
| Reason | Why — mandatory for sensitive actions |

**Rules**

- The audit log is read-only. No filters may hide failed attempts by default — a failed admin action is
  exactly what an auditor wants to see.
- Failed actions are shown with equal prominence to successful ones.
- `before_state` / `after_state` are not displayed by default in the list; they appear in a detail
  drawer, already redacted by the backend.

### 6.3 Confirmation requirements

| Action | Confirmation | Reason required |
| --- | --- | --- |
| Block user | Yes — states consequences | Yes |
| Unblock user | Yes | Yes |
| Change feature flag | Yes — shows old → new value | Yes |
| Any future destructive action | Yes | Yes |

Confirmation dialogs must name the target explicitly (email, flag key, user id). "Are you sure?" without
naming the target is not acceptable for actions affecting an account.

### 6.4 Access-control expectations

- The admin UI never stores tokens in a place that survives logout in a readable form, and never logs
  tokens.
- No admin data is cached in a shared cache or persisted to `localStorage` beyond non-sensitive UI
  preferences (filters, page size).
- Screens showing another user's data carry a visible "viewing user X" banner so an admin cannot mistake
  a user's account view for their own.

---

## 7. Screen → endpoint matrix

| Screen | Route | Endpoints used |
| --- | --- | --- |
| User list | `/admin/users` | `GET /api/admin/users` |
| User detail | `/admin/users/[userId]` | `GET /api/admin/users/{userId}` |
| Block user | dialog | `POST /api/admin/users/{userId}/block` |
| Unblock user | dialog | `POST /api/admin/users/{userId}/unblock` |
| Event feed | `/admin/events` | `GET /api/admin/events` |
| Event detail | drawer | `GET /api/admin/events?eventId=…`, `GET /api/admin/events?correlationId=…` |
| Orders | `/admin/orders` | `GET /api/admin/orders` |
| Positions | `/admin/positions` | `GET /api/admin/positions` |
| Trading stats | `/admin/trades` | `GET /api/admin/trades/stats` |
| System health | `/admin/system` | `GET /api/admin/system/status` |
| Error log | `/admin/system/errors` | `GET /api/admin/system/errors` |
| Feature flags | `/admin/flags` | `GET /api/admin/feature-flags`, `PATCH /api/admin/feature-flags/{key}` |
| Audit log | `/admin/audit` | `GET /api/admin/actions` |

No screen in this panel uses an endpoint that is not in this table. Adding a screen means adding a row
here **and** confirming the endpoint exists in `API.md`.

---

## 8. Feature flags screen — `/admin/flags`

**Endpoints:** `GET /api/admin/feature-flags`, `PATCH /api/admin/feature-flags/{key}`

**Columns:** `key`, `description`, `enabled`, `defaultValue`, `updatedBy`, `updatedAt`, `version`.

**Toggle flow**

1. Admin flips a switch.
2. Dialog shows: flag key, description, **old value → new value**, and a mandatory reason.
3. Submit sends `PATCH` with `{ enabled, reason }` and `If-Match: <version>`.
4. `409 VERSION_CONFLICT` ⇒ refetch the flag, show "someone else changed this flag", and require the
   admin to re-confirm against the new value. Never auto-retry a flag change.
5. On success, the row updates from the response — not from local state.

**Rules**

- Flags whose `defaultValue` is `false` are marked "safe default: off" so an operator understands what
  happens if the flag store is unavailable.
- The UI must not offer bulk "enable all".
- A flag change is never silent: it always carries a reason and always appears in the audit log.

---

## 9. What the admin panel must not do

- **No balance editing.** Balances are ledger-derived. There is no correction UI in v1; corrections are
  an operational procedure (`DATABASE.md` §4.5), not a button.
- **No user impersonation.**
- **No order cancellation on behalf of a user** (v1).
- **No event mutation or deletion.**
- **No "replay" button.**
- **No client-side financial calculation.** Every number is displayed as returned by the API.
- **No undocumented endpoint.** If the data is not in `API.md`, the screen does not ship.

---

## 10. Implementation status

| Area | Status |
| --- | --- |
| Layout and navigation | Not implemented |
| Users list / detail / block / unblock | Not implemented (backend endpoints not implemented either) |
| Event feed and detail | Not implemented |
| Orders / positions / stats | Not implemented |
| System health / error log | Not implemented |
| Feature flags | Not implemented |
| Audit log | Not implemented |

`frontend/app/admin/` exists as an empty directory. No page, component, or API client for the admin
panel has been written.
