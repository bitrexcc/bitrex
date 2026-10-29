# API Contract

**Status: PROPOSED — no endpoint in this document is implemented.** This is the authoritative contract
both the backend and frontend implement against. It is written before the code on purpose: the
frontend can build typed clients and screens from this document without guessing, and the backend can
implement without inventing fields.

**Authority.** If code and this document disagree, this document wins until a human approves a change.
Changing it requires coordination (`AGENTS.md` §8).

**Read with.** [`ARCHITECTURE.md`](ARCHITECTURE.md) (layers, ports, events) ·
[`DATABASE.md`](DATABASE.md) (persistence shapes) · [`ADMIN.md`](ADMIN.md) (which screens use which
endpoints) · [`DECISIONS.md`](DECISIONS.md) (why some fields are undecided).

---

## 1. Scope

Covers every endpoint currently proposed for Bitrex: authentication, market data, account, trading,
subscriptions/entitlements, and administration.

Does **not** cover: real-time streaming (undecided, ADR-015), billing/payments (out of scope), or
withdrawals (not a feature of a paper trading simulator).

---

## 2. Conventions

### 2.1 Base path and versioning

- All endpoints are under `/api/`.
- The current contract version is **v1**, expressed by the path prefix `/api/` (no `/v1/` segment).
  When a breaking change is unavoidable, a new prefix `/api/v2/` is introduced and v1 is deprecated per
  §12. Additive changes (new optional fields, new endpoints) do not require a version bump.
- All responses are `application/json; charset=utf-8`. Requests with a body must send
  `Content-Type: application/json`.

### 2.2 HTTP methods and semantics

| Method | Semantics | Idempotent |
| --- | --- | --- |
| `GET` | Read. Never changes state. | yes |
| `POST` | Create or trigger an action. | no (unless `Idempotency-Key` supplied) |
| `PATCH` | Partial update of a mutable field | no |
| `DELETE` | Cancel/remove a cancellable resource | yes (repeating returns the same terminal state) |

No `PUT` is used. No endpoint returns `204` where a body is useful; `204 No Content` is used only for
logout.

### 2.3 Authentication

**`PROPOSED — DECISION REQUIRED` (ADR-017).** The shape below is the working assumption; the token
transport may change to an `HttpOnly` cookie. The *requirement* — every non-public endpoint requires
authentication — does not change.

- Protected endpoints require `Authorization: Bearer <access_token>`.
- Public endpoints: `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/refresh`,
  `GET /api/market/instruments`, `GET /api/market/prices`, `GET /api/market/status`,
  `GET /api/plans`.
- Missing/invalid/expired token ⇒ `401 UNAUTHENTICATED`. The response never states *why* the token was
  rejected.

### 2.4 Authorization

| Level | Rule | Failure |
| --- | --- | --- |
| `public` | No token needed | — |
| `authenticated` | Valid token for an active account | `401` / `403 ACCOUNT_BLOCKED` |
| `self` | Authenticated **and** the resource belongs to the caller | `404 NOT_FOUND` (not `403`, to avoid resource enumeration) |
| `admin` | Authenticated, active, and holds the `admin` role, **enforced server-side** | `403 FORBIDDEN` |

Every `/api/admin/*` endpoint is `admin`. Frontend route hiding is **not** authorization; the backend
re-evaluates the role on every request and fails closed.

A blocked account receives `403 ACCOUNT_BLOCKED` on all authenticated endpoints except
`GET /api/auth/me`, which returns the account with `status: "blocked"` so the UI can explain the state.

### 2.5 Identifiers

- All resource IDs are opaque strings (UUIDv7 form, `0190f3c2-...`). Clients must treat them as opaque
  and must not parse or construct them.
- Path parameters are named in `camelCase` in the URL: `/api/orders/{orderId}`.

### 2.6 Numbers, money, and precision

**This is the most important convention in this document.**

- Every monetary value, price, quantity, rate, fee, and PnL field is a **JSON string** containing a
  decimal literal: `"65432.10"`, `"0.001"`, `"-12.5"`, `"0.00010000"`.
  Never a JSON number. JSON numbers are IEEE-754 doubles in most clients and silently lose precision.
- Format: optional `-`, digits, optional `.` and digits. No exponent notation (`1e-8` is invalid), no
  thousands separators, no currency symbols, no `+`.
- Field names ending in `Price`, `Quantity`, `Amount`, `Fee`, `Pnl`, `Rate`, `Balance`, `Margin`,
  `Notional` are always decimal strings.
- Integer counts (`leverage`, `page`, `total`) are JSON numbers.
- Clients must render these strings with `Intl.NumberFormat` on the *string* or a decimal library; they
  must not `parseFloat` a money field for calculation. Display formatting only.
- Precision per instrument is published in `GET /api/market/instruments` (`priceScale`,
  `quantityScale`, `tickSize`, `stepSize`, `minQuantity`, `minNotional`). Clients must not assume a
  global precision.

### 2.7 Timestamps

- All timestamps are ISO 8601 with an explicit UTC offset, always `Z`: `"2026-10-30T02:08:45.123Z"`.
- Millisecond precision. Clients must parse with a real date parser, not string slicing.
- `occurredAt` and `recordedAt` are distinct fields on events (see §2.14) and must be displayed
  distinctly.

### 2.8 Pagination

**Offset pagination** for entity lists (users, orders, positions, trades, ledger, plans):

Request: `?page=1&pageSize=20`
- `page` ≥ 1, default `1`.
- `pageSize` 1–100, default `20`. Values above 100 are clamped, not rejected.

Response envelope:

```json
{
  "items": [],
  "page": 1,
  "pageSize": 20,
  "total": 137,
  "hasNext": true
}
```

`total` is the count matching the filters, not the page size. Offset pagination is unstable under
concurrent inserts — acceptable for entity lists, not acceptable for the event feed.

**Cursor pagination** for the event feed and audit log (append-heavy, order-sensitive):

Request: `?limit=50&cursor=<opaque>`
Response:

```json
{
  "items": [],
  "nextCursor": "eyJzZXEiOjEyMzQ1fQ",
  "hasMore": true
}
```

The cursor is opaque and encodes the last seen ordering key. Clients must not construct cursors. An
invalid or expired cursor ⇒ `400 INVALID_CURSOR`.

### 2.9 Idempotency

`PROPOSED` (ADR-016). Applies to: `POST /api/orders`, `POST /api/positions/{positionId}/close`,
`POST /api/admin/users/{userId}/block`, `POST /api/admin/users/{userId}/unblock`.

- Clients **must** send `Idempotency-Key: <uuid>` on these endpoints.
- Missing key ⇒ `400 IDEMPOTENCY_KEY_REQUIRED`.
- Replay with the same key and the same body ⇒ the original response is returned with the original
  status code and an added header `Idempotent-Replay: true`.
- Same key with a different body ⇒ `409 IDEMPOTENCY_KEY_REUSED`.
- Keys are scoped per user and per endpoint, retained for a documented window (proposed: 24h).
- The frontend must generate the key when the user initiates the action and reuse it across retries of
  that same action — and generate a fresh key for a new action.

### 2.10 Filtering and sorting

- Filters are query parameters, documented per endpoint. Unknown query parameters ⇒ `400
  UNKNOWN_QUERY_PARAMETER` (strict: silent ignoring hides client bugs).
- Multi-value filters use repeated parameters: `?status=open&status=partially_filled`.
- `sort` accepts a documented field list with an optional `-` prefix for descending:
  `?sort=-createdAt`. Undocumented sort fields ⇒ `400 INVALID_SORT_FIELD`.

### 2.11 Optimistic concurrency

Mutable resources expose `version` (monotonic integer). Clients that update a resource must send
`If-Match: <version>`. A stale version ⇒ `409 VERSION_CONFLICT` with the current representation in
`details`. Applies to `PATCH /api/admin/feature-flags/{key}`.

### 2.12 Rate limiting

**`PROPOSED — DECISION REQUIRED`** on exact limits (`SECURITY.md` §5). Contract shape:

- Rate-limited responses return `429 RATE_LIMITED` with headers `Retry-After`, `X-RateLimit-Limit`,
  `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
- Limits are applied to `POST /api/auth/login`, `POST /api/auth/register`, `POST /api/orders`, and
  `POST /api/positions/{positionId}/close`.

### 2.13 Correlation and request tracing

- Clients may send `X-Correlation-Id`. If absent, the backend generates one.
- Every response echoes `X-Correlation-Id`.
- The same value appears in error bodies (`correlationId`), in `admin_actions`, and in the event log
  where applicable. Support requests quote it.

### 2.14 Event semantics in API responses

Where an endpoint returns an event or an event list, both timestamps are present:

- `occurredAt` — when the business fact happened.
- `recordedAt` — when it was persisted.
- `sequence` — the global insertion counter. It is **persistence order, not causal order** across
  concurrent activity.
- `correlationId` / `causationId` — traceability.

Clients must not present `sequence` as "the order things happened in the world".

---

## 3. Errors

### 3.1 Error envelope

Every non-2xx response has exactly this shape:

```json
{
  "error": {
    "code": "INSUFFICIENT_MARGIN",
    "message": "Not enough available margin for this order.",
    "details": [
      { "field": "quantity", "issue": "exceeds_available_margin", "meta": { "required": "1200.00", "available": "950.00" } }
    ],
    "correlationId": "0190f3c2-7c1a-7b3e-9c2d-1a2b3c4d5e6f",
    "retryable": false
  }
}
```

- `code` — stable, machine-readable, `SCREAMING_SNAKE_CASE`. Clients switch on this, never on `message`.
- `message` — human-readable, safe to display, never contains internals.
- `details` — optional array; for validation errors, one entry per offending field.
- `correlationId` — always present.
- `retryable` — whether the client may retry the identical request safely.

No stack traces, SQL, file paths, or dependency versions, ever.

### 3.2 Error code registry

| Code | HTTP | Meaning | Retryable |
| --- | --- | --- | --- |
| `VALIDATION_ERROR` | 400 | Request body/params failed validation | no |
| `UNKNOWN_QUERY_PARAMETER` | 400 | Undocumented query parameter supplied | no |
| `INVALID_SORT_FIELD` | 400 | Undocumented sort field | no |
| `INVALID_CURSOR` | 400 | Malformed/expired pagination cursor | no |
| `IDEMPOTENCY_KEY_REQUIRED` | 400 | Required `Idempotency-Key` missing | no |
| `UNAUTHENTICATED` | 401 | Missing/invalid/expired credentials | no |
| `INVALID_CREDENTIALS` | 401 | Login failed (generic — no user enumeration) | no |
| `TOKEN_EXPIRED` | 401 | Access token expired; refresh may help | yes (after refresh) |
| `FORBIDDEN` | 403 | Authenticated but not permitted | no |
| `ACCOUNT_BLOCKED` | 403 | Account is blocked by an administrator | no |
| `ENTITLEMENT_REQUIRED` | 403 | Plan does not include the feature | no |
| `FEATURE_DISABLED` | 403 | Feature flag is off | no |
| `NOT_FOUND` | 404 | Resource does not exist or is not visible to caller | no |
| `METHOD_NOT_ALLOWED` | 405 | Wrong method for path | no |
| `CONFLICT` | 409 | Generic state conflict | no |
| `VERSION_CONFLICT` | 409 | `If-Match` version is stale | yes (after refetch) |
| `IDEMPOTENCY_KEY_REUSED` | 409 | Same key, different body | no |
| `EMAIL_ALREADY_REGISTERED` | 409 | Registration conflict | no |
| `ORDER_NOT_CANCELLABLE` | 409 | Order already terminal | no |
| `POSITION_ALREADY_CLOSED` | 409 | Position has no open quantity | no |
| `INSUFFICIENT_MARGIN` | 422 | Not enough available margin | no |
| `INSUFFICIENT_BALANCE` | 422 | Not enough available balance | no |
| `INVALID_QUANTITY` | 422 | Fails step/min/precision rules | no |
| `INVALID_PRICE` | 422 | Fails tick/precision rules | no |
| `LEVERAGE_EXCEEDS_LIMIT` | 422 | Leverage above instrument cap | no |
| `MARKET_CLOSED` | 422 | Instrument not tradable | no |
| `MARKET_DATA_STALE` | 503 | Cannot price risk off a stale quote | yes |
| `RATE_LIMITED` | 429 | Too many requests | yes (after `Retry-After`) |
| `INTERNAL_ERROR` | 500 | Unexpected server error | yes |
| `SERVICE_UNAVAILABLE` | 503 | Dependency unavailable | yes |
| `DEPENDENCY_TIMEOUT` | 504 | Upstream timed out | yes |

New codes are added to this table **before** they are returned. Undocumented codes are a bug.

### 3.3 Validation error details

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed.",
    "details": [
      { "field": "quantity", "issue": "too_small", "meta": { "min": "0.001" } },
      { "field": "orderType", "issue": "invalid_enum", "meta": { "allowed": ["market", "limit"] } }
    ],
    "correlationId": "...",
    "retryable": false
  }
}
```

`field` uses dot/bracket notation for nesting (`takeProfit.triggerPrice`). All validation failures in
one request are reported together, not one at a time.

---

## 4. Endpoint index

| # | Method | Path | Auth | Entitlement | Purpose |
| --- | --- | --- | --- | --- | --- |
| 5.1 | POST | `/api/auth/register` | public | — | Create account |
| 5.2 | POST | `/api/auth/login` | public | — | Authenticate |
| 5.3 | POST | `/api/auth/logout` | authenticated | — | End session (conditional) |
| 5.4 | POST | `/api/auth/refresh` | refresh token | — | Rotate access token (conditional) |
| 5.5 | GET | `/api/auth/me` | authenticated | — | Current identity |
| 6.1 | GET | `/api/market/prices` | public | — | Current prices |
| 6.2 | GET | `/api/market/instruments` | public | — | Instrument catalogue |
| 6.3 | GET | `/api/market/status` | public | — | Market data health |
| 7.1 | GET | `/api/account` | authenticated | — | Account overview |
| 7.2 | GET | `/api/account/balance` | authenticated | — | Derived balances |
| 7.3 | GET | `/api/account/ledger` | authenticated | — | Ledger entries |
| 8.1 | POST | `/api/orders` | authenticated | `trading.place_order` | Place order |
| 8.2 | GET | `/api/orders` | authenticated | — | List own orders |
| 8.3 | GET | `/api/orders/{orderId}` | authenticated (self) | — | Order detail |
| 8.4 | DELETE | `/api/orders/{orderId}` | authenticated (self) | — | Cancel order |
| 8.5 | GET | `/api/positions` | authenticated | — | List own positions |
| 8.6 | GET | `/api/positions/{positionId}` | authenticated (self) | — | Position detail |
| 8.7 | POST | `/api/positions/{positionId}/close` | authenticated (self) | `trading.close_position` | Close position |
| 8.8 | GET | `/api/trades` | authenticated | — | Own fills |
| 9.1 | GET | `/api/plans` | public | — | Available plans |
| 9.2 | GET | `/api/subscription` | authenticated | — | Current subscription |
| 9.3 | GET | `/api/entitlements` | authenticated | — | Resolved entitlements |
| 10.1 | GET | `/api/admin/users` | admin | — | List users |
| 10.2 | GET | `/api/admin/users/{userId}` | admin | — | User detail |
| 10.3 | POST | `/api/admin/users/{userId}/block` | admin | — | Block user |
| 10.4 | POST | `/api/admin/users/{userId}/unblock` | admin | — | Unblock user |
| 10.5 | GET | `/api/admin/events` | admin | — | Event feed |
| 10.6 | GET | `/api/admin/orders` | admin | — | Cross-user orders |
| 10.7 | GET | `/api/admin/positions` | admin | — | All open positions |
| 10.8 | GET | `/api/admin/trades/stats` | admin | — | Aggregate trading stats |
| 10.9 | GET | `/api/admin/system/status` | admin | — | System health |
| 10.10 | GET | `/api/admin/system/errors` | admin | — | Error log |
| 10.11 | GET | `/api/admin/feature-flags` | admin | — | List flags |
| 10.12 | PATCH | `/api/admin/feature-flags/{key}` | admin | — | Update flag (audited) |
| 10.13 | GET | `/api/admin/actions` | admin | — | Admin audit log |
| 10.14 | POST | `/api/admin/users/{userId}/roles` | admin | — | Change roles — `DECISION REQUIRED` |

---

## 5. Authentication

> **`PROPOSED — DECISION REQUIRED` (ADR-017).** The session model is not final. Endpoints 5.3 and 5.4
> exist only if a refresh-token model is chosen; with a pure server-side session cookie, `logout`
> remains and `refresh` disappears. Field names below are the working assumption.

### 5.1 `POST /api/auth/register`

Create an account. Grants the initial virtual balance per ADR-017 (open: whether registration grants it
immediately).

- **Auth:** public. **Entitlement:** none.
- **Request**

```json
{ "email": "trader@example.com", "password": "correct horse battery staple", "displayName": "Trader One" }
```

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `email` | string | yes | RFC 5322 subset, ≤ 254 chars, normalized to lowercase, must be unique |
| `password` | string | yes | 12–128 chars; rejected if in a breached-password list (policy: `SECURITY.md` §4) |
| `displayName` | string | no | 2–64 chars, printable, trimmed |

- **Response `201`**

```json
{
  "user": { "id": "0190f3c2-...", "email": "trader@example.com", "displayName": "Trader One",
            "status": "active", "createdAt": "2026-10-30T02:08:45.123Z" },
  "accessToken": "<opaque or JWT>",
  "expiresIn": 900
}
```

- **Errors:** `400 VALIDATION_ERROR`, `409 EMAIL_ALREADY_REGISTERED`, `429 RATE_LIMITED`.
- **Idempotency:** not required; duplicate registration is caught by the unique email constraint.
- **Audit:** emits `user.registered`; records IP and user agent for security review.

### 5.2 `POST /api/auth/login`

- **Auth:** public. **Entitlement:** none.
- **Request** `{ "email": "...", "password": "..." }`
- **Response `200`** — same shape as 5.1's response.
- **Errors:** `401 INVALID_CREDENTIALS` (generic, identical for unknown email, wrong password, and
  blocked account), `429 RATE_LIMITED`, `400 VALIDATION_ERROR`.
- **Audit:** success emits `session.created`; failure increments a counter and is logged **without the
  password** and without distinguishing the failure reason in the response.

### 5.3 `POST /api/auth/logout` — conditional

- **Auth:** authenticated. **Request:** empty body (or `{ "allDevices": false }`).
- **Response `204`.** Revokes the current session/refresh token.
- **Errors:** `401 UNAUTHENTICATED`.
- **Audit:** emits `session.revoked`.

### 5.4 `POST /api/auth/refresh` — conditional

- **Auth:** refresh token (cookie or body, per ADR-017).
- **Response `200`** `{ "accessToken": "...", "expiresIn": 900 }`.
- **Errors:** `401 UNAUTHENTICATED` (invalid/revoked/expired refresh token — requires re-login),
  `409 CONFLICT` if reuse of a rotated token is detected (treated as theft: revoke the family).
- **Idempotency:** refresh tokens are single-use; a replay is a security event, not a retry.

### 5.5 `GET /api/auth/me`

- **Auth:** authenticated. Returns the caller's identity even when blocked (`status: "blocked"`).
- **Response `200`**

```json
{
  "id": "0190f3c2-...", "email": "trader@example.com", "displayName": "Trader One",
  "status": "active", "roles": ["user"], "createdAt": "...", "lastLoginAt": "...",
  "emailVerified": false
}
```

- **Errors:** `401 UNAUTHENTICATED`.

---

## 6. Market data

> All prices are decimal strings. `lastPrice` and `markPrice` are **separate** fields — which one drives
> PnL and liquidation is `DECISION REQUIRED` (ADR-006). Clients must display the distinction and must
> not assume they are equal.

### 6.1 `GET /api/market/prices`

- **Auth:** public.
- **Query:** `symbols` (optional, repeated; max 50). Omitted ⇒ all instruments.
- **Response `200`**

```json
{
  "prices": [
    {
      "symbol": "BTCUSDT-PERP",
      "lastPrice": "65432.10",
      "markPrice": "65428.75",
      "indexPrice": "65420.00",
      "bidPrice": "65431.00",
      "askPrice": "65433.00",
      "change24hPercent": "1.24",
      "high24h": "66100.00",
      "low24h": "63800.00",
      "volume24h": "18432.55",
      "sourceTimestamp": "2026-10-30T02:08:40.000Z",
      "receivedAt": "2026-10-30T02:08:40.120Z",
      "stale": false
    }
  ],
  "asOf": "2026-10-30T02:08:45.000Z"
}
```

- `stale` is computed by the backend against a documented threshold. Clients **must** render stale data
  as stale and must not enable order entry on a stale symbol.
- **Errors:** `400 VALIDATION_ERROR` (unknown symbol ⇒ `404 NOT_FOUND` with `details.symbol`).
- **Entitlement:** none. **Audit:** none (read-only, high frequency).
- **Rate limiting:** applies; see §2.12.

### 6.2 `GET /api/market/instruments`

- **Auth:** public.
- **Query:** `status` (optional: `trading` | `reduce_only` | `halted`), `symbols` (optional).
- **Response `200`**

```json
{
  "instruments": [
    {
      "symbol": "BTCUSDT-PERP",
      "baseAsset": "BTC", "quoteAsset": "USDT",
      "contractType": "perpetual",
      "status": "trading",
      "priceScale": 2, "quantityScale": 3,
      "tickSize": "0.10", "stepSize": "0.001",
      "minQuantity": "0.001", "minNotional": "10.00",
      "maxLeverage": 20,
      "makerFeeRate": "0.000200", "takerFeeRate": "0.000500",
      "maintenanceMarginRate": "0.0050"
    }
  ]
}
```

- `priceScale`/`quantityScale` tell the client how many decimals to *display and validate locally*; the
  backend still validates authoritatively.
- `maxLeverage`, `makerFeeRate`, `takerFeeRate`, `maintenanceMarginRate` are **`PROPOSED — DECISION
  REQUIRED`** values pending ADR-009/ADR-011. The fields exist; their values are placeholders.
- **Errors:** `400 VALIDATION_ERROR`.

### 6.3 `GET /api/market/status`

- **Auth:** public.
- **Response `200`**

```json
{
  "provider": "simulated",
  "connected": true,
  "lastUpdateAt": "2026-10-30T02:08:40.120Z",
  "stalenessThresholdSeconds": 5,
  "instrumentsTrading": 3,
  "instrumentsHalted": 0,
  "degraded": false
}
```

- **Errors:** none beyond `500 INTERNAL_ERROR`; a degraded provider is reported in the body, not as an
  error, so the UI can show partial service.

---

## 7. Account

### 7.1 `GET /api/account`

- **Auth:** authenticated (`self`). **Entitlement:** none.
- **Response `200`**

```json
{
  "userId": "0190f3c2-...",
  "status": "active",
  "currency": "USDT",
  "createdAt": "...",
  "balance": { "available": "9500.00", "reservedMargin": "500.00", "wallet": "10000.00" },
  "equity": "10120.00",
  "unrealizedPnl": "120.00",
  "marginRatio": "0.0494",
  "openPositionsCount": 1,
  "openOrdersCount": 2
}
```

- `wallet` is the ledger-derived balance. `equity` = `wallet + unrealizedPnl` and is **not** a ledger
  figure. `marginRatio` semantics are `DECISION REQUIRED` (ADR-011).
- **Errors:** `401`, `403 ACCOUNT_BLOCKED`.

### 7.2 `GET /api/account/balance`

- **Auth:** authenticated (`self`).
- **Query:** `include` (optional: `accounts`) — when present, returns per-ledger-account breakdown.
- **Response `200`**

```json
{
  "currency": "USDT",
  "available": "9500.00",
  "reservedMargin": "500.00",
  "wallet": "10000.00",
  "equity": "10120.00",
  "unrealizedPnl": "120.00",
  "asOf": "2026-10-30T02:08:45.000Z",
  "accounts": [
    { "kind": "AVAILABLE", "balance": "9500.00" },
    { "kind": "RESERVED_MARGIN", "balance": "500.00" }
  ]
}
```

- **Contract rule:** the response names every figure explicitly. There is no field called `balance`
  without a qualifier — ambiguity between wallet / available / equity is the failure mode this contract
  prevents (`ARCHITECTURE.md` §6.4).
- **Errors:** `401`, `403 ACCOUNT_BLOCKED`.

### 7.3 `GET /api/account/ledger`

- **Auth:** authenticated (`self`).
- **Query:** `page`, `pageSize`, `entryType` (repeated), `from`, `to` (ISO timestamps), `sort`
  (`-postedAt` default).
- **Response `200`** — offset envelope whose `items` are ledger entries:

```json
{
  "items": [
    {
      "entryId": "0190f3c3-...",
      "transactionId": "0190f3c3-...",
      "accountKind": "AVAILABLE",
      "direction": "credit",
      "amount": "500.00",
      "currency": "USDT",
      "entryType": "margin_released",
      "referenceType": "position",
      "referenceId": "0190f3c2-...",
      "postedAt": "2026-10-30T02:07:11.000Z",
      "description": "Margin released on position close"
    }
  ],
  "page": 1, "pageSize": 20, "total": 42, "hasNext": true
}
```

- `entryType` enum: `initial_balance` | `margin_reserved` | `margin_released` | `realized_pnl` |
  `fee` | `funding` | `liquidation_adjustment` | `correction`. **`PROPOSED`** — final taxonomy follows
  ADR-015.
- Ledger entries are **immutable**; there is no update or delete endpoint, by design.
- **Errors:** `400 VALIDATION_ERROR`, `401`, `403 ACCOUNT_BLOCKED`.

---

## 8. Trading

> **All trading endpoints are gated by unresolved decisions.** `POST /api/orders` cannot be implemented
> until ADR-007 (position mode), ADR-011 (margin), ADR-023 (quantity units), and ADR-024 (margin mode)
> are resolved. The contract below is the target shape; fields marked `PROPOSED` may change.

### 8.1 `POST /api/orders`

- **Auth:** authenticated. **Authorization:** `self`.
- **Entitlement:** `trading.place_order` — `IEntitlementService.check(userId, "trading.place_order")`
  must run before validation of business rules.
- **Idempotency:** `Idempotency-Key` **required** (§2.9).
- **Request**

```json
{
  "symbol": "BTCUSDT-PERP",
  "side": "buy",
  "orderType": "limit",
  "quantity": "0.050",
  "price": "64000.00",
  "timeInForce": "GTC",
  "reduceOnly": false,
  "leverage": 10,
  "marginMode": "isolated",
  "takeProfit": { "triggerPrice": "68000.00", "triggerBy": "mark" },
  "stopLoss": { "triggerPrice": "61000.00", "triggerBy": "mark" },
  "clientOrderId": "my-strategy-001"
}
```

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `symbol` | string | yes | Must exist and be `trading` |
| `side` | enum `buy`\|`sell` | yes | |
| `orderType` | enum `market`\|`limit` | yes | `stop_market`/`stop_limit` **not** in v1 (`PROPOSED`) |
| `quantity` | decimal string | yes | > 0, aligned to `stepSize`, ≥ `minQuantity`, notional ≥ `minNotional` |
| `price` | decimal string | required for `limit` | aligned to `tickSize`; must be absent/ignored for `market` |
| `timeInForce` | enum `GTC`\|`IOC`\|`FOK` | no, default `GTC` | |
| `reduceOnly` | boolean | no, default `false` | |
| `leverage` | integer | no | 1..`maxLeverage`; `LEVERAGE_EXCEEDS_LIMIT` otherwise. `PROPOSED — DECISION REQUIRED` (ADR-011) |
| `marginMode` | enum `isolated`\|`cross` | no | `PROPOSED — DECISION REQUIRED` (ADR-024); v1 may accept only one value |
| `takeProfit` / `stopLoss` | object | no | See §8.9 |
| `clientOrderId` | string | no | ≤ 36 chars, unique per user; echoed back |

- **Response `201`**

```json
{
  "order": {
    "orderId": "0190f3c4-...",
    "clientOrderId": "my-strategy-001",
    "symbol": "BTCUSDT-PERP",
    "side": "buy",
    "orderType": "limit",
    "status": "open",
    "quantity": "0.050",
    "filledQuantity": "0.000",
    "remainingQuantity": "0.050",
    "price": "64000.00",
    "averageFillPrice": null,
    "timeInForce": "GTC",
    "reduceOnly": false,
    "leverage": 10,
    "marginMode": "isolated",
    "takeProfit": { "triggerPrice": "68000.00", "triggerBy": "mark" },
    "stopLoss": { "triggerPrice": "61000.00", "triggerBy": "mark" },
    "createdAt": "2026-10-30T02:08:45.123Z",
    "updatedAt": "2026-10-30T02:08:45.123Z",
    "cancelledAt": null
  }
}
```

- **Status enum:** `pending` | `open` | `partially_filled` | `filled` | `cancelled` | `rejected` |
  `expired`. `pending` exists only if asynchronous acceptance is introduced; v1 may return `open`
  directly.
- **Errors:** `400 VALIDATION_ERROR` / `IDEMPOTENCY_KEY_REQUIRED`, `401`, `403 ACCOUNT_BLOCKED` /
  `ENTITLEMENT_REQUIRED` / `FEATURE_DISABLED`, `404 NOT_FOUND` (symbol), `422 INSUFFICIENT_MARGIN` /
  `INVALID_QUANTITY` / `INVALID_PRICE` / `LEVERAGE_EXCEEDS_LIMIT` / `MARKET_CLOSED` /
  `INSUFFICIENT_BALANCE`, `429 RATE_LIMITED`, `503 MARKET_DATA_STALE`.
- **Events:** `order.placed`, then `order.accepted`/`order.rejected`, `funds.reserved` where margin is
  locked, and `order.filled`/`order.partially_filled` if it executes immediately.
- **Audit:** order creation is recorded for the user's own history; it is not an admin action.

### 8.2 `GET /api/orders`

- **Auth:** authenticated. Returns **only the caller's** orders.
- **Query:** `page`, `pageSize`, `symbol`, `status` (repeated), `side`, `orderType`, `from`, `to`,
  `sort` (`-createdAt` default; also `createdAt`, `updatedAt`).
- **Response `200`** — offset envelope of order objects (§8.1).
- **Errors:** `400 VALIDATION_ERROR`, `401`.

### 8.3 `GET /api/orders/{orderId}`

- **Auth:** authenticated (`self`). Another user's order ⇒ `404 NOT_FOUND` (no enumeration).
- **Response `200`** — order object.
- **Errors:** `401`, `404 NOT_FOUND`.

### 8.4 `DELETE /api/orders/{orderId}`

**Cancellation semantics (explicit):**

- Cancels the **remaining** quantity. Already-filled quantity is not reversed; the resulting position
  and fees stand.
- Idempotent: cancelling an already-`cancelled` order returns `200` with the current order (same
  terminal state). Cancelling a `filled` or `rejected` order ⇒ `409 ORDER_NOT_CANCELLABLE`.
- Cancellation is **not** guaranteed: a fill may race the cancel. The response reflects the actual
  outcome — if the order filled first, the response is `409 ORDER_NOT_CANCELLABLE` with the current
  order in `details`, or `200` with `status: "filled"` if cancellation lost the race but the order is
  terminal. The client must re-read the order rather than assume success.
- Releasing reserved margin happens in the same transaction as the status change.
- **Auth:** authenticated (`self`). **Entitlement:** none (cancelling is always allowed — blocking
  users from reducing risk would be harmful).
- **Response `200`** — the order object with `status: "cancelled"` and `cancelledAt` set.
- **Errors:** `401`, `404 NOT_FOUND`, `409 ORDER_NOT_CANCELLABLE`, `503 MARKET_DATA_STALE`.
- **Events:** `order.cancelled`, `funds.released`.

### 8.5 `GET /api/positions`

- **Auth:** authenticated. Only the caller's positions.
- **Query:** `page`, `pageSize`, `symbol`, `status` (`open`\|`closed`), `side`, `sort`
  (`-openedAt` default).
- **Response `200`** — offset envelope of position objects:

```json
{
  "items": [
    {
      "positionId": "0190f3c5-...",
      "symbol": "BTCUSDT-PERP",
      "positionSide": "long",
      "status": "open",
      "quantity": "0.050",
      "entryPrice": "64000.00",
      "markPrice": "65428.75",
      "liquidationPrice": "60150.00",
      "leverage": 10,
      "marginMode": "isolated",
      "initialMargin": "320.00",
      "maintenanceMargin": "16.00",
      "unrealizedPnl": "71.44",
      "realizedPnl": "0.00",
      "openedAt": "2026-10-30T02:08:45.123Z",
      "updatedAt": "2026-10-30T02:09:00.000Z",
      "closedAt": null
    }
  ],
  "page": 1, "pageSize": 20, "total": 1, "hasNext": false
}
```

- `positionSide` exists even in one-way mode (ADR-007) so hedge mode is additive.
- `liquidationPrice` semantics depend on ADR-006/011/024 and are `PROPOSED`.
- `unrealizedPnl` is derived at request time from the current mark price — it is **not** stored, and it
  is **not** part of the ledger balance (`ARCHITECTURE.md` §6.4).
- **Errors:** `401`.

### 8.6 `GET /api/positions/{positionId}`

- **Auth:** authenticated (`self`); another user's position ⇒ `404`.
- **Response `200`** — position object, plus `fills` (last 20 fills for this position, summary shape).
- **Errors:** `401`, `404 NOT_FOUND`.

### 8.7 `POST /api/positions/{positionId}/close`

- **Auth:** authenticated (`self`).
- **Entitlement:** `trading.close_position` — checked, though it is expected to always be allowed
  (closing reduces risk).
- **Idempotency:** `Idempotency-Key` required.
- **Request** (optional body)

```json
{ "quantity": "0.020", "closeType": "market" }
```

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `quantity` | decimal string | no | Omit ⇒ close entire position. Must be ≤ open quantity, aligned to `stepSize` |
| `closeType` | enum `market` | no, default `market` | Limit-close is `PROPOSED` and not in v1 |

- **Response `200`** — the resulting position (`status: "closed"` when fully closed) plus
  `closingFills` array.
- **Errors:** `400`, `401`, `404`, `409 POSITION_ALREADY_CLOSED`, `503 MARKET_DATA_STALE`.
- **Events:** `position.reduced` or `position.closed`, `realized_pnl`, `fee.charged`,
  `margin_released`.
- **Semantics:** closing realizes PnL into the ledger. It is a real state transition, not a UI action.

### 8.8 `GET /api/trades`

- **Auth:** authenticated. Only the caller's fills.
- **Query:** `page`, `pageSize`, `symbol`, `orderId`, `positionId`, `from`, `to`, `sort`
  (`-executedAt` default).
- **Response `200`**

```json
{
  "items": [
    {
      "tradeId": "0190f3c6-...",
      "orderId": "0190f3c4-...",
      "positionId": "0190f3c5-...",
      "symbol": "BTCUSDT-PERP",
      "side": "buy",
      "positionSide": "long",
      "price": "64000.00",
      "quantity": "0.050",
      "notional": "3200.00",
      "fee": "1.60",
      "feeCurrency": "USDT",
      "feeRate": "0.000500",
      "realizedPnl": "0.00",
      "liquidityRole": "taker",
      "executedAt": "2026-10-30T02:08:45.123Z"
    }
  ],
  "page": 1, "pageSize": 20, "total": 1, "hasNext": false
}
```

- **Terminology (binding):** an **order** is an instruction; a **trade**/**fill** is an execution; a
  **position** is the resulting exposure. One order can produce many trades. Never use them
  interchangeably in field names, UI labels, or code.
- **Errors:** `401`, `400 VALIDATION_ERROR`.

### 8.9 Take-profit / stop-loss semantics

**Design choice: TP/SL are order configuration, not separate resources.** They are submitted as
`takeProfit` and `stopLoss` on `POST /api/orders` and echoed on the order and its resulting position.

- **Trigger basis:** `triggerBy: "mark" | "last"`. **`PROPOSED — DECISION REQUIRED` (ADR-006).** The
  default is `mark`; this must be confirmed before implementation, because it changes which price
  liquidates and which exits a position.
- **Attachment:** TP/SL attach to the position the order opens (or to the order while resting —
  `DECISION REQUIRED`). If the parent order is cancelled before any fill, attached TP/SL are cancelled
  with it.
- **Execution:** when the trigger price is crossed, a **market order** is submitted for the attached
  quantity, with `reduceOnly: true`. Trigger→execution is not atomic; slippage is possible and must be
  surfaced in the UI.
- **Amend/cancel:** TP/SL may be replaced by `PATCH /api/orders/{orderId}` — **`PROPOSED`, not in v1.**
  Until then, changing TP/SL means cancelling the order (if resting) or closing and reopening the
  position. This limitation is stated here so the frontend does not invent an endpoint.
- **Partial fills:** if the parent fills partially, TP/SL apply to the filled quantity. Behavior on
  later fills is `DECISION REQUIRED`.
- **Events:** `order.placed` (trigger order), `order.filled` on execution, plus the usual position and
  ledger events.

---

## 9. Subscriptions and entitlements

### 9.1 `GET /api/plans`

- **Auth:** public.
- **Response `200`**

```json
{
  "plans": [
    {
      "planId": "free",
      "name": "Free",
      "description": "All currently implemented features.",
      "priceMonthly": "0.00",
      "currency": "USD",
      "features": ["trading.place_order", "trading.close_position", "admin.access"],
      "isDefault": true,
      "active": true
    }
  ]
}
```

- `priceMonthly` is a decimal string. Billing is not implemented; the field is informational.
- **Errors:** none beyond `500`.

### 9.2 `GET /api/subscription`

- **Auth:** authenticated.
- **Response `200`**

```json
{
  "userId": "0190f3c2-...",
  "planId": "free",
  "status": "active",
  "startedAt": "2026-10-30T02:08:45.123Z",
  "currentPeriodEnd": null,
  "cancelAtPeriodEnd": false
}
```

- `status` enum: `active` | `past_due` | `cancelled` | `expired`. **`PROPOSED`** — no billing exists, so
  only `active` occurs today.
- **Errors:** `401`.

### 9.3 `GET /api/entitlements`

- **Auth:** authenticated.
- **Purpose:** the resolved answer to "what may this user do?", so the UI never re-derives it.
- **Response `200`**

```json
{
  "planId": "free",
  "accountStatus": "active",
  "entitlements": [
    { "featureKey": "trading.place_order", "allowed": true, "source": "plan", "reason": null },
    { "featureKey": "trading.close_position", "allowed": true, "source": "plan", "reason": null }
  ],
  "evaluatedAt": "2026-10-30T02:08:45.123Z"
}
```

- **Contract rule:** `allowed` reflects **entitlement only**. It does **not** mean the action will
  succeed — account status, feature flags, risk checks, and market state are evaluated separately
  server-side. `accountStatus` is returned alongside so the UI can explain a blocked account, but the
  UI must not treat `allowed: true` as permission.
- **Errors:** `401`, `403 ACCOUNT_BLOCKED`.

---

## 10. Administration

Every endpoint in this section:

- **Auth:** authenticated **and** `admin` role, enforced by a backend dependency on every route.
- Returns `403 FORBIDDEN` for authenticated non-admins and `401 UNAUTHENTICATED` without a token.
- **Audit:** every **mutation** writes an `admin_actions` row (actor, target, action, timestamp,
  outcome, correlation ID) and emits an event. Reads are logged at `info` with the actor.
- Never returns password hashes, tokens, or secret values.

### 10.1 `GET /api/admin/users`

- **Query:** `page`, `pageSize`, `q` (email/displayName substring, case-insensitive), `status`
  (`active`\|`blocked`), `planId`, `createdFrom`, `createdTo`, `sort` (`-createdAt` default).
- **Response `200`**

```json
{
  "items": [
    {
      "userId": "0190f3c2-...",
      "email": "trader@example.com",
      "displayName": "Trader One",
      "status": "active",
      "planId": "free",
      "walletBalance": "10000.00",
      "equity": "10120.00",
      "openPositionsCount": 1,
      "createdAt": "2026-10-30T02:08:45.123Z",
      "lastActivityAt": "2026-10-30T02:09:00.000Z"
    }
  ],
  "page": 1, "pageSize": 20, "total": 1, "hasNext": false
}
```

- `walletBalance` and `equity` are computed per user; a large page is expensive — `pageSize` is capped
  at 100 and the query must be documented as a known cost.
- **Errors:** `400 VALIDATION_ERROR`, `401`, `403 FORBIDDEN`.

### 10.2 `GET /api/admin/users/{userId}`

- **Response `200`** — user detail: identity, status, roles, plan, balances, open positions summary,
  recent orders (last 10), recent ledger entries (last 10), `blockedAt`, `blockedReason`, `blockedBy`,
  `lastActivityAt`, `createdAt`.
- **Errors:** `401`, `403`, `404 NOT_FOUND`.

### 10.3 `POST /api/admin/users/{userId}/block`

- **Idempotency:** `Idempotency-Key` required.
- **Request**

```json
{ "reason": "Suspected abuse of simulated fills", "notifyUser": false }
```

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `reason` | string | **yes** | 5–500 chars; stored in `admin_actions` and on the user record |
| `notifyUser` | boolean | no, default `false` | Notification is `PROPOSED`; no mailer exists |

- **Response `200`** — updated user object (with `status: "blocked"`).
- **Semantics:** blocking prevents authentication-dependent actions but **does not** liquidate or close
  positions, and does not delete data. Whether open orders are cancelled on block is `DECISION
  REQUIRED` (see `SECURITY.md` §10). Blocking is reversible.
- **Errors:** `400`, `401`, `403`, `404`, `409 CONFLICT` (already blocked ⇒ returns `200` with current
  state instead).
- **Audit:** `admin_actions` row + `user.blocked` event.

### 10.4 `POST /api/admin/users/{userId}/unblock`

- Same shape as 10.3 (`reason` required). **Response `200`** — updated user.
- **Audit:** `admin_actions` row + `user.unblocked` event.
- **Errors:** `400`, `401`, `403`, `404`.

### 10.5 `GET /api/admin/events`

- **Pagination:** **cursor** (§2.8) — `limit` (default 50, max 200), `cursor`.
- **Query:** `eventType` (repeated), `userId`, `aggregateType`, `aggregateId`, `correlationId`,
  `eventId` (exact lookup), `from`, `to` (filter on `occurredAt`), `order` (`asc`\|`desc` on
  `sequence`, default `desc`).
- **Response `200`**

```json
{
  "items": [
    {
      "eventId": "0190f3c7-...",
      "eventType": "order.filled",
      "eventVersion": 1,
      "aggregateType": "order",
      "aggregateId": "0190f3c4-...",
      "userId": "0190f3c2-...",
      "sequence": 10423,
      "occurredAt": "2026-10-30T02:08:45.123Z",
      "recordedAt": "2026-10-30T02:08:45.201Z",
      "correlationId": "0190f3c2-7c1a-7b3e-9c2d-1a2b3c4d5e6f",
      "causationId": "0190f3c6-...",
      "payload": { "tradeId": "0190f3c6-...", "price": "64000.00", "quantity": "0.050" }
    }
  ],
  "nextCursor": "eyJzZXEiOjEwNDIzfQ",
  "hasMore": true
}
```

- `sequence` is **persistence order**. `occurredAt` may not be monotonic. The UI must label both.
- `payload` is returned verbatim (versioned by `eventVersion`). The API does not transform payloads.
- **Errors:** `400 INVALID_CURSOR` / `VALIDATION_ERROR`, `401`, `403`.

### 10.6 `GET /api/admin/orders`

- **Query:** `page`, `pageSize`, `userId`, `symbol`, `status` (repeated), `side`, `orderType`, `from`,
  `to`, `sort`.
- **Response `200`** — offset envelope; each item is an order object plus `userId` and `userEmail`.
- **Errors:** `400`, `401`, `403`.

### 10.7 `GET /api/admin/positions`

- **Query:** `page`, `pageSize`, `userId`, `symbol`, `status` (default `open`), `side`, `sort`.
- **Response `200`** — offset envelope; each item is a position object plus `userId` and `userEmail`,
  with `unrealizedPnl` computed at request time from the current mark price.
- **Errors:** `400`, `401`, `403`.

### 10.8 `GET /api/admin/trades/stats`

- **Query:** `from`, `to` (required), `symbol` (optional), `granularity` (`hour`\|`day`, default `day`).
- **Response `200`**

```json
{
  "window": { "from": "2026-10-01T00:00:00.000Z", "to": "2026-10-30T00:00:00.000Z", "granularity": "day" },
  "totals": {
    "tradeCount": 1520,
    "volumeNotional": "4821000.00",
    "feesCollected": "2410.50",
    "realizedPnl": "-1820.10",
    "activeUsers": 37,
    "liquidationCount": 3
  },
  "series": [
    { "bucketStart": "2026-10-01T00:00:00.000Z", "tradeCount": 54, "volumeNotional": "172000.00", "activeUsers": 9 }
  ],
  "definitions": {
    "volumeNotional": "Sum of trade.price * trade.quantity over executed trades in the window.",
    "activeUsers": "Distinct users with at least one executed trade in the window.",
    "realizedPnl": "Sum of trade.realizedPnl for the user side; excludes unrealized PnL."
  }
}
```

- **Every statistic is defined in the response and in `ADMIN.md` §4.3.** An undefined statistic is not
  shippable — two people will read the same number differently.
- **Errors:** `400 VALIDATION_ERROR` (missing/invalid window), `401`, `403`.

### 10.9 `GET /api/admin/system/status`

- **Response `200`**

```json
{
  "status": "degraded",
  "checkedAt": "2026-10-30T02:08:45.123Z",
  "components": [
    { "name": "database", "status": "ok", "latencyMs": 4, "message": null },
    { "name": "market_data", "status": "degraded", "latencyMs": 812, "message": "last update 12s ago" },
    { "name": "event_store", "status": "ok", "latencyMs": 3, "message": null }
  ],
  "marketData": { "provider": "simulated", "connected": true, "lastUpdateAt": "...", "staleInstruments": 1 },
  "build": { "version": "0.0.0-scaffold", "commit": "unknown" }
}
```

- `status` per component: `ok` | `degraded` | `down`. Messages are operator-facing and contain no
  secrets or connection strings.
- **Errors:** `401`, `403`. A down database makes this endpoint return `503` — the health endpoint must
  not itself crash the process.

### 10.10 `GET /api/admin/system/errors`

- **Pagination:** cursor (§2.8).
- **Query:** `severity` (repeated: `error`\|`warning`\|`critical`), `from`, `to`, `correlationId`,
  `limit`, `cursor`.
- **Response `200`**

```json
{
  "items": [
    {
      "errorId": "0190f3c8-...",
      "severity": "error",
      "code": "MARKET_DATA_STALE",
      "message": "Refused to price risk off a stale quote.",
      "occurredAt": "2026-10-30T02:08:45.123Z",
      "correlationId": "0190f3c2-...",
      "userId": "0190f3c2-...",
      "requestPath": "POST /api/orders",
      "redactedContext": { "symbol": "BTCUSDT-PERP", "stalenessSeconds": 12 }
    }
  ],
  "nextCursor": null,
  "hasMore": false
}
```

- **Redaction is mandatory:** `redactedContext` never contains tokens, passwords, cookies, connection
  strings, or raw request bodies. Stack traces are not returned over the API — only stored server-side
  with restricted access.
- **Errors:** `400`, `401`, `403`.

### 10.11 `GET /api/admin/feature-flags`

- **Query:** `page`, `pageSize`, `q`, `enabled`.
- **Response `200`**

```json
{
  "items": [
    {
      "key": "trading.market_orders_enabled",
      "description": "Allow market orders.",
      "enabled": true,
      "defaultValue": false,
      "updatedBy": "0190f3c2-...",
      "updatedAt": "2026-10-29T10:00:00.000Z",
      "version": 3
    }
  ],
  "page": 1, "pageSize": 20, "total": 1, "hasNext": false
}
```

- **Errors:** `400`, `401`, `403`.

### 10.12 `PATCH /api/admin/feature-flags/{key}`

- **Concurrency:** `If-Match: <version>` required (§2.11). Stale ⇒ `409 VERSION_CONFLICT`.
- **Request**

```json
{ "enabled": false, "reason": "Disabling market orders during incident INC-42" }
```

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `enabled` | boolean | yes | |
| `reason` | string | **yes** | 5–500 chars; mandatory for an auditable switch |

- **Response `200`** — updated flag with incremented `version`.
- **Errors:** `400`, `401`, `403`, `404 NOT_FOUND`, `409 VERSION_CONFLICT`.
- **Audit:** `admin_actions` row (old value, new value, reason) + `feature_flag.changed` event.
  Flag changes are **never** silent.

### 10.13 `GET /api/admin/actions`

- **Pagination:** cursor.
- **Query:** `actorId`, `targetType`, `targetId`, `action`, `outcome` (`success`\|`failure`), `from`,
  `to`, `correlationId`, `limit`, `cursor`.
- **Response `200`**

```json
{
  "items": [
    {
      "actionId": "0190f3c9-...",
      "actorId": "0190f3c2-...",
      "actorEmail": "admin@example.com",
      "action": "user.blocked",
      "targetType": "user",
      "targetId": "0190f3ca-...",
      "outcome": "success",
      "reason": "Suspected abuse of simulated fills",
      "occurredAt": "2026-10-30T02:08:45.123Z",
      "correlationId": "0190f3c2-..."
    }
  ],
  "nextCursor": null,
  "hasMore": false
}
```

- **Errors:** `400`, `401`, `403`.

### 10.14 `POST /api/admin/users/{userId}/roles` — `PROPOSED — DECISION REQUIRED`

Admin role provisioning is undecided (ADR-022). **Do not implement this endpoint** until that ADR is
resolved. It is documented here only so the shape is not invented later under time pressure.

- Proposed request: `{ "roles": ["admin"], "reason": "..." }`; response `200` with the updated user;
  fully audited. Risk: privilege escalation — requires `super_admin` in any real design.

---

## 11. OpenAPI and typed clients

The contract above is authoritative. The machine-readable schema is generated **from the backend
implementation**, not hand-written, so it cannot drift:

1. Backend defines Pydantic request/response models per endpoint (Presentation layer only).
2. FastAPI emits `/api/openapi.json`; it is committed as a build artifact once routes exist.
3. Frontend generates TypeScript types from that schema (`openapi-typescript` or equivalent) into
   `frontend/types/api.gen.ts` — **generated, never hand-edited**.
4. Until generation exists, the frontend hand-writes types in `frontend/types/api.ts` that mirror this
   document, with a header comment stating they are provisional and must be replaced by generated
   types. Hand-written types may not contradict this document; a contradiction is a bug in the types.

**Until routes exist, `/api/openapi.json` does not exist.** No one should assume it does. The frontend
must not ship a mock server that pretends otherwise (`AGENTS.md` §8).

---

## 12. Changing this contract

1. Propose the change in `backend/docs/proposals/` or `frontend/docs/proposals/` with: affected
   endpoints, exact field diffs, backward-compatibility assessment, and migration impact on the other
   side.
2. A human merges the change into this document **first**.
3. Backend implements; frontend adapts. Neither side implements against an unmerged proposal.
4. **Additive changes** (new optional request field, new response field, new endpoint) are non-breaking.
   **Breaking changes** (removing/renaming a field, changing a type, tightening validation, changing a
   status code) require deprecation: announce in this section, keep the old shape for at least one
   release, then remove.
5. Deprecated fields are marked `DEPRECATED` here with the replacement and removal target. They are not
   silently deleted.

### Changelog

| Date | Change | Author |
| --- | --- | --- |
| 2026-10-30 | Initial proposed contract (scaffold) | Foundation agent |
