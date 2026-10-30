# API Contract

**Authority:** this document is the authoritative contract for the Bitrex HTTP API. It describes the
**proposed** initial surface; **none of these endpoints exist yet** — there is no application code in
this repository. The frontend implements typed clients against this document; the backend implements
routes that match it. Neither side may extend, rename or reinterpret it without the coordination
process in [`../AGENTS.md`](../AGENTS.md) §3.

**Machine-readable projection:** once routes exist, FastAPI's OpenAPI document is generated from the
backend and must agree with this document. OpenAPI cannot express semantics such as entitlement
gating, idempotency or authorization intent; those live here (see ADR-0003, ADR-0025).

Anything not decided by business requirements is marked **PROPOSED — DECISION REQUIRED** and must not
be treated as final. Decision identifiers refer to [`DECISIONS.md`](DECISIONS.md).

- Contract version: `0.1.0` (pre-implementation)
- Base path: `/api`
- Media type: `application/json; charset=utf-8` (requests and responses)

---

## 1. Conventions

### 1.1 Transport and encoding

- All endpoints live under `/api/`. No API is served from the web root.
- JSON only. `multipart/form-data` is not used by this contract. Requests with a body must send
  `Content-Type: application/json`.
- Unknown request fields are **rejected** (`400 VALIDATION_ERROR`) so typos cannot be silently
  ignored. (`PROPOSED` — strictness is deliberate; relax only with a coordinated contract change.)
- Response bodies are always JSON, including errors. No `204` responses (see §1.6).
- Text is UTF-8. Numbers that represent money, prices, quantities, rates or PnL are **decimal
  strings** (see §1.4). Integers used for counts are JSON numbers.
- Both `snake_case` and `camelCase` are considered at odds with the existing draft contract; this
  document uses **camelCase** for JSON fields. Pydantic serialisation aliases must preserve it.

### 1.2 Identifiers

- Resource identifiers are UUID v4 strings in canonical lowercase form, serialised as JSON strings.
- `instrumentId` is a UUID; each instrument also has a human `symbol` (e.g. `BTCUSDT`).
- Clients must treat identifiers as opaque strings and must not derive meaning from their format.
- `clientOrderId` is a client-supplied idempotency handle for order creation: ASCII, 1–36 characters,
  unique per user. It is not a server-generated resource id (`PROPOSED`, see ADR-0019).

### 1.3 Timestamps

- All timestamps are RFC 3339 / ISO 8601 in UTC with an explicit `Z` suffix and millisecond
  precision: `2026-10-30T12:34:56.789Z`.
- `occurredAt` means business time; `recordedAt` / `createdAt` mean persistence time. They are not
  interchangeable, and the difference is meaningful in the event log.
- Server time is authoritative. Clients must not compute expiry or "stale" decisions from local
  clocks; responses carry the timestamps needed for those decisions.

### 1.4 Decimals (money, prices, quantities, rates)

- Every monetary, price, quantity, fee, funding, margin and PnL value is encoded as a **decimal
  string**: `"1234.50000000"`, `"0.00042"`, `"-17.25"`. Never a JSON float.
- Clients must parse these into a decimal type (e.g. a decimal library), never into a JS `number`,
  before arithmetic or display formatting.
- Precision/rounding policy: ADR-0007 (**PROPOSED**). Percentages and rates are also decimal strings
  (`"0.0004"` = 4 bps).
- Empty/`null` is distinct from zero: use `null` for "not applicable", never `"0"` as a stand-in.

### 1.5 Authentication

- Protected endpoints require `Authorization: Bearer <accessToken>`.
- Access tokens are short-lived JWTs (ADR-0005, **PROPOSED — DECISION REQUIRED**). Expired/invalid
  tokens yield `401 TOKEN_EXPIRED` / `401 UNAUTHENTICATED`.
- Refresh is performed by `POST /api/auth/refresh`; under the proposed model the refresh token is an
  `HttpOnly; Secure; SameSite=Lax` cookie scoped to `/api/auth` and is never readable by JavaScript.
  The browser must send `credentials: "include"` for auth endpoints.
- `POST /api/auth/logout` is present in this contract because the proposed model has revocable
  server-side sessions. If a stateless-token decision is made instead, logout semantics change — do
  not implement logout as a client-side token discard only.
- The frontend must not persist access tokens in `localStorage`/`sessionStorage` (**PROPOSED**:
  in-memory only, refreshed on load).

### 1.6 Status codes

| Code | Used for |
| --- | --- |
| `200` | Successful read, update, or action with a response body |
| `201` | Resource created (`POST /api/auth/register`, `POST /api/orders`) |
| `400` | Malformed body/query, schema validation failure |
| `401` | Missing/invalid credentials, expired token |
| `403` | Authenticated but not allowed (role, ownership, blocked account, entitlement) |
| `404` | Resource does not exist **or** is not visible to the caller |
| `409` | State conflict (duplicate email, idempotency reuse, order not cancelable) |
| `422` | Semantically valid request rejected by business rules (insufficient margin, precision, min notional) |
| `429` | Rate limited; `Retry-After` header (seconds) |
| `500` | Unexpected server error (no internals leaked) |
| `503` | Dependency unavailable (database, market data) |

No `204`: action endpoints return a JSON representation of the affected resource or an explicit
result object, so clients can update state without a follow-up read.

### 1.7 Standard request headers

| Header | Where | Meaning |
| --- | --- | --- |
| `Authorization: Bearer …` | protected endpoints | Access token |
| `Content-Type: application/json` | bodies | Required for requests with a body |
| `Idempotency-Key` | money-adjacent POSTs (§5) | Opaque client-generated key, 8–128 chars |
| `X-Request-Id` | all | Optional client correlation id; echoed in responses and error bodies |
| `Accept-Language` | optional | Reserved for future localisation; ignored today |

### 1.8 Standard response headers

| Header | Meaning |
| --- | --- |
| `X-Request-Id` | Server-visible correlation id for support and logs |
| `Retry-After` | Seconds, on `429`/`503` |
| `Cache-Control: no-store` | All authenticated responses (personal data) |
| `Idempotent-Replay: true` | Set when a request was answered from an idempotency record |

---

## 2. Errors

Single error envelope for every non-2xx response:

```json
{
  "error": {
    "code": "INSUFFICIENT_MARGIN",
    "message": "Insufficient free margin for this order.",
    "details": [
      { "field": "quantity", "issue": "required margin 250.00 exceeds free margin 100.00" }
    ],
    "requestId": "3f1c9a2e-5b6d-4f5e-9a01-2c3d4e5f6a7b",
    "timestamp": "2026-10-30T12:34:56.789Z"
  }
}
```

- `code` — stable, machine-readable, uppercase snake case. Clients branch on `code`, never on
  `message`.
- `message` — safe, user-presentable, **generic where security requires it** (§9). Never contains
  stack traces, SQL, internal hostnames, token values, or whether a password was close.
- `details` — optional array of field-level issues; `field` uses dot/bracket paths (`quantity`,
  `takeProfit.triggerPrice`).
- `requestId` — correlates to server logs; always present.
- `timestamp` — server time of the error.
- Unknown codes must be handled by clients as a generic failure, not as success.

### 2.1 Error code registry

| Code | HTTP | Meaning |
| --- | --- | --- |
| `VALIDATION_ERROR` | 400 | Request schema/format invalid, unknown field, bad decimal string |
| `INVALID_CURSOR` | 400 | Pagination cursor malformed or expired |
| `UNAUTHENTICATED` | 401 | No credentials supplied |
| `INVALID_CREDENTIALS` | 401 | Login failed (generic; never says which part was wrong) |
| `TOKEN_EXPIRED` | 401 | Access token expired — refresh and retry once |
| `INVALID_TOKEN` | 401 | Token malformed, wrong audience/issuer, or revoked |
| `FORBIDDEN` | 403 | Authenticated, not permitted (ownership/role) |
| `ADMIN_REQUIRED` | 403 | Admin role missing on an `/api/admin/*` endpoint |
| `ACCOUNT_BLOCKED` | 403 | Account is blocked/suspended (distinct from plan entitlement) |
| `FEATURE_NOT_AVAILABLE` | 403 | Entitlement check denied the feature |
| `NOT_FOUND` | 404 | Resource absent or not visible to the caller |
| `EMAIL_ALREADY_REGISTERED` | 409 | Registration email conflict |
| `IDEMPOTENCY_KEY_REUSED` | 409 | Same key, different request body |
| `DUPLICATE_CLIENT_ORDER_ID` | 409 | `clientOrderId` already used by this user |
| `ORDER_NOT_CANCELABLE` | 409 | Order already filled/canceled/rejected |
| `POSITION_NOT_OPEN` | 409 | Close requested for a non-open position |
| `MARKET_CLOSED` | 409 | Trading disabled for the instrument (if market hours exist) |
| `INSUFFICIENT_MARGIN` | 422 | Free margin below the requirement |
| `INVALID_LEVERAGE` | 422 | Leverage outside the instrument's allowed range |
| `PRECISION_VIOLATION` | 422 | Price/quantity violates tick or step size |
| `BELOW_MIN_NOTIONAL` | 422 | `price × quantity` below the instrument minimum |
| `RISK_LIMIT_EXCEEDED` | 422 | Position/notional limit exceeded |
| `ORDER_WOULD_BE_INVALID` | 422 | e.g. reducing a non-existent exposure (mode-dependent — see ADR-0008) |
| `RATE_LIMITED` | 429 | Too many requests |
| `INTERNAL_ERROR` | 500 | Unexpected failure; `requestId` is the only useful detail |
| `MARKET_DATA_UNAVAILABLE` | 503 | Provider unreachable/erroring |
| `MARKET_DATA_STALE` | 503 | Latest price older than the allowed staleness window |
| `SERVICE_UNAVAILABLE` | 503 | Database or another dependency unavailable |

Adding, removing or renaming a code is a contract change. `NOT_IMPLEMENTED` is **not** part of the
production registry: scaffolding endpoints must not be registered at all rather than returning a fake
success or a permanent 501.

---

## 3. Pagination and filtering

All collection endpoints use **cursor pagination** (stable under inserts, no deep-offset cost).

Query parameters:

| Parameter | Type | Default | Rules |
| --- | --- | --- | --- |
| `limit` | integer | `50` | 1–200; outside range → `400 VALIDATION_ERROR` |
| `cursor` | string | absent | Opaque, server-issued; never constructed or parsed by clients |

Response envelope:

```json
{
  "data": [ { "id": "…" } ],
  "pagination": { "limit": 50, "hasMore": true, "nextCursor": "eyJpZCI6Ii4uLiJ9" }
}
```

- `nextCursor` is `null` exactly when `hasMore` is `false`. Do not loop when `nextCursor` is null.
- Cursors are scoped to the endpoint+filter combination; reusing one with different filters returns
  `400 INVALID_CURSOR`.
- Single-resource responses are returned **unwrapped** (the resource object itself). Only collections
  use the `{ data, pagination }` envelope.

Filtering conventions:

- Repeated query params are OR within a field (`?status=OPEN&status=PARTIALLY_FILLED`), AND across
  fields.
- Time filters use `from`/`to` (inclusive `from`, exclusive `to`), RFC 3339, limited to a maximum
  window per endpoint (**PROPOSED**: 31 days for order/trade history, 7 days for event feeds; the
  backend enforces and returns `400 VALIDATION_ERROR` beyond it).
- Text search (`q`) is case-insensitive, trimmed, minimum 2 characters.
- Sort order is fixed per endpoint and documented there; clients must not assume a server-side sort
  they can influence unless documented.

---

## 4. Versioning and compatibility

- The path prefix `/api` is stable. Breaking changes require a new documented major contract version
  and a coordinated migration; additive fields are allowed without a path change.
- Clients must ignore unknown response fields (forward compatibility) but servers reject unknown
  request fields (§1.1).
- Enum values may be **added**; clients must handle unknown enum values with a neutral fallback
  ("Unknown") rather than crashing. Removing enum values is breaking.
- Deprecations are announced in this document and in the response of the affected endpoint
  (`Deprecation` / `Sunset` headers) before removal.

---

## 5. Idempotency

Implements ADR-0019 (**PROPOSED**).

- `Idempotency-Key` is **required** on: `POST /api/orders`, `POST /api/positions/{positionId}/close`,
  `POST /api/admin/users/{userId}/block`, `POST /api/admin/users/{userId}/unblock`,
  `PATCH /api/admin/feature-flags/{key}`. It is ignored on safe methods.
- Key scope: per authenticated user + route + path params. Length 8–128, opaque.
- Same key + same request body → the stored original response, with `Idempotent-Replay: true`.
- Same key + different body → `409 IDEMPOTENCY_KEY_REUSED` (the original attempt is **not**
  re-executed).
- A key may be reused only after the retention window (24h, `PROPOSED`).
- Order creation additionally enforces `DUPLICATE_CLIENT_ORDER_ID` on the natural business key, so a
  lost response is recoverable by `GET /api/orders?clientOrderId=…` even without a key.
- Idempotent replay never bypasses authorization or entitlement checks at replay time.

---

## 6. Authorization, entitlements and audit

Evaluation order on the backend (ADR-0018 and `ARCHITECTURE.md` §7):

```text
authenticate → authorize (role/ownership) → account status → entitlement → risk/business rules
```

- **Ownership:** `/api/account/*`, `/api/orders*`, `/api/positions*`, `/api/trades` are scoped to the
  authenticated user. Requesting another user's object returns `404 NOT_FOUND` (not `403`) so
  existence is not leaked.
- **Admin:** every `/api/admin/*` endpoint requires the admin role and returns `403 ADMIN_REQUIRED`
  otherwise — including for unauthenticated admin attempts (`401` first, then `403`). Route hiding in
  the frontend is not authorization.
- **Entitlements:** endpoints marked *Premium-capable* call `IEntitlementService.check` before
  execution. Today's policy allows all implemented features on the free plan (ADR-0018), but the check
  exists and a denial returns `403 FEATURE_NOT_AVAILABLE` with `details: [{ field: "featureKey" }]`.
- **Blocked accounts** (`ACCOUNT_BLOCKED`) are a security state, not a plan state: blocking does not
  change entitlements, and entitlement denial does not block login.
- **Audit:** the endpoints marked *Audited* write an `admin_actions` row (actor, target, action,
  timestamp, outcome, correlation id, redacted metadata). Auth endpoints write security events
  (login success/failure, token reuse detected) without secrets.

---

## 7. Wire schemas

These schemas are referenced by the endpoints. Decimal fields are strings (§1.4). `…` denotes a
field whose values are enumerated in the referenced table.

### 7.1 User and auth

**`User`**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | |
| `email` | string | Never returned for other users via non-admin endpoints |
| `displayName` | string | 1–64 chars |
| `status` | enum | `ACTIVE`, `BLOCKED`, `SUSPENDED` (**PROPOSED** — `SUSPENDED` semantics undecided) |
| `roles` | string[] | `USER`, `ADMIN`; computed by the backend, never accepted from the client |
| `createdAt` | timestamp | Registration time |
| `lastActiveAt` | timestamp \| null | Last authenticated activity |

**`AuthSession`**

| Field | Type | Notes |
| --- | --- | --- |
| `accessToken` | string | JWT; **omit from any log** |
| `expiresIn` | integer | Seconds until the access token expires |
| `tokenType` | string | Always `"Bearer"` |
| `user` | `User` | |

The refresh token is **not** in the body (cookie only, ADR-0005).

### 7.2 Market data

**`Instrument`**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | |
| `symbol` | string | e.g. `BTCUSDT` |
| `baseAsset` / `quoteAsset` | string | e.g. `BTC` / `USDT` |
| `contractType` | enum | `PERPETUAL` (only value supported by the scaffold; see ADR-0010) |
| `status` | enum | `ACTIVE`, `SUSPENDED`, `DELISTED` |
| `priceTickSize` | decimal string | Minimum price increment |
| `quantityStepSize` | decimal string | Minimum quantity increment |
| `minQuantity` | decimal string | |
| `minNotional` | decimal string | |
| `maxLeverage` | integer | Configured per instrument, not hardcoded |
| `contractMultiplier` | decimal string | `1` under the proposed linear model (ADR-0010) |
| `marginModeSupport` | enum[] | `ISOLATED`, `CROSS` — populated only after ADR-0009 |
| `launchAt` | timestamp \| null | |

**`MarketPrice`**

| Field | Type | Notes |
| --- | --- | --- |
| `instrumentId` | string (uuid) | |
| `symbol` | string | |
| `lastPrice` | decimal string \| null | |
| `markPrice` | decimal string \| null | `null` when the provider supplies none (ADR-0011) |
| `priceSource` | enum | `MARK`, `LAST`, `NONE` — which price the platform considers authoritative |
| `updatedAt` | timestamp | Provider timestamp of the quote |
| `isStale` | boolean | Server-computed staleness flag; frontend must display it, never recompute from local time |

**`MarketStatus`**

| Field | Type | Notes |
| --- | --- | --- |
| `status` | enum | `OPERATIONAL`, `DEGRADED`, `UNAVAILABLE` |
| `provider` | string | Adapter identifier (never a URL with credentials) |
| `lastUpdateAt` | timestamp \| null | |
| `tradingEnabled` | boolean | Global kill switch state for order placement |

### 7.3 Account and ledger

**`Account`**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | Virtual account |
| `userId` | string (uuid) | |
| `status` | enum | `ACTIVE`, `FROZEN` (**PROPOSED**) |
| `settlementAsset` | string | e.g. `USDT` |
| `createdAt` | timestamp | |

**`Balance`**

| Field | Type | Notes |
| --- | --- | --- |
| `settlementAsset` | string | |
| `collateralBalance` | decimal string | Derived from the ledger (sum of `COLLATERAL` entries) |
| `reservedMargin` | decimal string | Derived from the ledger (`RESERVED_MARGIN`) |
| `unrealizedPnl` | decimal string | **Not** a ledger entry; from positions × mark price |
| `equity` | decimal string | `collateralBalance + reservedMargin + unrealizedPnl` |
| `freeMargin` | decimal string | `equity − reservedMargin − Σ requirements` (formula finalised by ADR-0012) |
| `realizedPnlTotal` | decimal string | Ledger-derived, informational |
| `asOf` | timestamp | When the snapshot was computed |
| `priceSource` | enum | `MARK`, `LAST`, `NONE` — which prices produced `unrealizedPnl` |

Equity is a snapshot, not a stored balance. Collateral and unrealized PnL must never be added twice
(`ARCHITECTURE.md` §6). Clients must render `asOf` alongside the numbers.

**`LedgerEntry`**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | |
| `transactionId` | string (uuid) | Groups the zero-sum posting set |
| `accountType` | enum | `COLLATERAL`, `RESERVED_MARGIN`, `REALIZED_PNL` |
| `entryType` | enum | `INITIAL_GRANT`, `MARGIN_RESERVE`, `MARGIN_RELEASE`, `REALIZED_PNL`, `FEE`, `FUNDING`, `LIQUIDATION_ADJUSTMENT`, `CORRECTION` |
| `amount` | decimal string | **Signed**; positive = credit to the account, negative = debit |
| `asset` | string | |
| `referenceType` | enum \| null | `ORDER`, `TRADE`, `POSITION`, `FUNDING_ROUND`, `ADMIN_ADJUSTMENT` |
| `referenceId` | string (uuid) \| null | |
| `description` | string \| null | Human-readable, never contains secrets |
| `postedAt` | timestamp | Immutable posting time |

Ledger entries are **immutable**; there is no create/update/delete endpoint for them. History is
read-only and append-only.

### 7.4 Trading

**`Order`**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | |
| `clientOrderId` | string \| null | Client idempotency handle |
| `instrumentId` / `symbol` | string | |
| `type` | enum | `MARKET`, `LIMIT`, `STOP_MARKET`, `STOP_LIMIT`, `TAKE_PROFIT_MARKET`, `TAKE_PROFIT_LIMIT` |
| `side` | enum | `BUY`, `SELL` |
| `positionSide` | enum | `LONG`, `SHORT`, `BOTH` — `BOTH` only valid in one-way mode (ADR-0008) |
| `status` | enum | `PENDING_TRIGGER`, `OPEN`, `PARTIALLY_FILLED`, `FILLED`, `CANCELED`, `REJECTED`, `EXPIRED` |
| `price` | decimal string \| null | Limit price; `null` for market orders |
| `triggerPrice` | decimal string \| null | Required for stop/take-profit types |
| `triggerBy` | enum \| null | `MARK_PRICE`, `LAST_PRICE` — **PROPOSED** (see ADR-0011) |
| `quantity` | decimal string | Base-asset units (ADR-0010) |
| `filledQuantity` | decimal string | Cumulative |
| `averageFillPrice` | decimal string \| null | |
| `reduceOnly` | boolean | Cannot increase exposure when `true` |
| `timeInForce` | enum | `GTC`, `IOC`, `FOK` |
| `leverage` | integer \| null | Position leverage requested at entry |
| `marginMode` | enum \| null | `ISOLATED`, `CROSS` — final set gated by ADR-0009 |
| `takeProfit` / `stopLoss` | `ProtectiveOrderConfig` \| null | See §7.4.1 |
| `rejectionReason` | string \| null | Machine-readable code, safe to display |
| `createdAt` / `updatedAt` | timestamp | |
| `canceledAt` / `filledAt` | timestamp \| null | |
| `version` | integer | Optimistic concurrency token; clients echo it when a conditional mutation is added |

Order state machine (**PROPOSED**):

```text
PENDING_TRIGGER ──trigger──▶ OPEN ──(partial fill)──▶ PARTIALLY_FILLED ──▶ FILLED
        │                      │                          │
        └──cancel/expire───────┴──────────────────────────┴──▶ CANCELED / EXPIRED
accepted but invalid at execution ──▶ REJECTED
```

**`ProtectiveOrderConfig`** (TP/SL attached to an order)

| Field | Type | Notes |
| --- | --- | --- |
| `triggerPrice` | decimal string | Required |
| `triggerBy` | enum | `MARK_PRICE`, `LAST_PRICE` |
| `price` | decimal string \| null | `null` ⇒ market-on-trigger |
| `quantity` | decimal string \| null | `null` ⇒ whole position (must be ≤ position size) |
| `isActive` | boolean | Present in responses; `false` means cancelled/triggered |
| `resultingOrderId` | string \| null | The actual order created when triggered |

**`Fill`** (an execution — never the same thing as an order)

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | |
| `orderId` | string (uuid) | Many fills per order |
| `positionId` | string (uuid) \| null | `null` only for fills that do not open/increase a position (mode-dependent) |
| `instrumentId` / `symbol` | string | |
| `side` | enum | `BUY`, `SELL` |
| `price` | decimal string | Execution price |
| `quantity` | decimal string | |
| `notional` | decimal string | `price × quantity × contractMultiplier` |
| `fee` | decimal string | Signed or absolute? **PROPOSED**: non-negative absolute amount; direction implied by `feeDirection` |
| `feeAsset` | string | |
| `feeRate` | decimal string | Effective rate applied |
| `liquidityRole` | enum | `MAKER`, `TAKER` |
| `realizedPnl` | decimal string \| null | `null` for opening fills |
| `executedAt` | timestamp | |

**`Position`**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | |
| `instrumentId` / `symbol` | string | |
| `side` | enum | `LONG`, `SHORT` |
| `status` | enum | `OPEN`, `CLOSED`, `LIQUIDATING`, `LIQUIDATED` |
| `quantity` | decimal string | Current open size |
| `entryPrice` | decimal string | Volume-weighted average |
| `markPrice` | decimal string \| null | From the server snapshot |
| `notional` | decimal string | |
| `leverage` | integer | |
| `marginMode` | enum | `ISOLATED`, `CROSS` (ADR-0009) |
| `isolatedMargin` | decimal string \| null | `null` in cross mode |
| `liquidationPrice` | decimal string \| null | `null` when not computable under the current policy |
| `unrealizedPnl` | decimal string | Mark-to-market; never written to the ledger |
| `realizedPnl` | decimal string | Cumulative for this position |
| `maintenanceMargin` | decimal string | Per ADR-0012 |
| `openedAt` / `updatedAt` | timestamp | |
| `closedAt` | timestamp \| null | |
| `version` | integer | |

An order is an **intent**, a fill is an **execution**, a position is **net exposure**. The API never
conflates them, and the frontend must not either.

### 7.5 Plans and entitlements

**`Plan`**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | |
| `code` | string | `FREE` initially |
| `name` | string | |
| `description` | string \| null | |
| `features` | `{ featureKey, limitValue?, limitUnit? }[]` | Plan→feature configuration |
| `isDefault` | boolean | The plan assigned on registration |

Billing fields are absent by design (ADR-0023); there is no price, checkout, or payment method in
this contract.

**`Subscription`**

| Field | Type | Notes |
| --- | --- | --- |
| `plan` | `Plan` | |
| `status` | enum | `ACTIVE`, `CANCELED`, `EXPIRED` (**PROPOSED**) |
| `startedAt` | timestamp | |
| `currentPeriodEnd` | timestamp \| null | `null` for the free plan |

**`Entitlement`**

| Field | Type | Notes |
| --- | --- | --- |
| `featureKey` | string | Stable key, e.g. `orders.advanced_types` |
| `allowed` | boolean | Resolved decision |
| `source` | enum | `PLAN`, `FLAG`, `DEFAULT` — why this decision was made |
| `reason` | string \| null | Debuggable, non-sensitive |

### 7.6 Admin

**`AdminUserSummary`** — every field on `User`, plus:

| Field | Type | Notes |
| --- | --- | --- |
| `balance` | `Balance` \| null | `null` if no account exists |
| `openPositionCount` | integer | |
| `openOrderCount` | integer | |
| `lastActivityAt` | timestamp \| null | Login or last authenticated request (**PROPOSED**: which one) |
| `blockedAt` / `blockedReason` | timestamp \| null / string \| null | |

**`EventRecord`**

| Field | Type | Notes |
| --- | --- | --- |
| `eventId` | string (uuid) | Stable identity |
| `eventType` | string | e.g. `order.accepted.v1` |
| `schemaVersion` | integer | |
| `aggregateType` / `aggregateId` | string | |
| `aggregateVersion` | integer | Per-aggregate ordering |
| `sequence` | integer | Global consumption order (gap-tolerant) |
| `userId` | string (uuid) \| null | |
| `occurredAt` / `recordedAt` | timestamp | Business vs persistence time |
| `correlationId` / `causationId` | string \| null | |
| `payload` | object | Versioned JSON; decimal strings only, no secrets |

**`AdminOrder`** — `Order` plus `userId`, `userEmail` (admin-only), and `ipAddress`? **PROPOSED —
DECISION REQUIRED** (minimise personal data; default: omit IP).

**`AdminPosition`** — `Position` plus `userId`, `userStatus`.

**`TradeStats`**

| Field | Type | Notes |
| --- | --- | --- |
| `window` | object | `{ from, to }` actually applied |
| `totalVolume` | decimal string | Σ `notional` of fills in the window |
| `totalFills` | integer | |
| `totalFees` | decimal string | |
| `activeUsers` | integer | Distinct users with ≥1 fill in the window |
| `openPositions` | integer | Current, not windowed |
| `openOrderCount` | integer | Current, not windowed |

Every statistic must state its window and definition in the UI; a number without a definition is a
bug.

**`AdminAction`** — one audited administrative operation.

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | |
| `actorUserId` | string (uuid) | The admin who acted (server-derived, never client-supplied) |
| `actorEmail` | string | Snapshot at action time |
| `action` | string | Stable action key, e.g. `user.block`, `feature_flag.update` |
| `targetType` / `targetId` | string / string \| null | e.g. `USER` + user id |
| `outcome` | enum | `SUCCESS`, `FAILURE`, `DENIED` |
| `reason` | string \| null | Operator-supplied justification, redacted |
| `correlationId` | string \| null | Ties the action to the request and its events |
| `metadata` | object | Redacted, schema-versioned; no secrets or tokens |
| `occurredAt` | timestamp | When the action was attempted (business time) |
| `recordedAt` | timestamp | When the audit row was written |

**`SystemStatus`**

| Field | Type | Notes |
| --- | --- | --- |
| `database` | `{ status, latencyMs }` | `OK`, `DEGRADED`, `DOWN` |
| `marketData` | `{ status, provider, lastUpdateAt, stalenessSeconds }` | |
| `tradingEnabled` | boolean | Kill switch |
| `appVersion` | string | Build identifier |
| `serverTime` | timestamp | |
| `uptimeSeconds` | integer | |

**`ErrorRecord`**

| Field | Type | Notes |
| --- | --- | --- |
| `id` | string (uuid) | |
| `severity` | enum | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `message` | string | **Redacted**; never tokens, passwords, or full request bodies |
| `errorCode` | string \| null | API error code when applicable |
| `requestId` / `correlationId` | string \| null | |
| `userId` | string \| null | Only when not sensitive |
| `occurredAt` | timestamp | |
| `metadata` | object | Redacted key/values |

**`FeatureFlag`**

| Field | Type | Notes |
| --- | --- | --- |
| `key` | string | Stable, namespaced (`trading.stop_orders`) |
| `description` | string | |
| `enabled` | boolean | Effective value |
| `defaultEnabled` | boolean | Safe default used when unreadable |
| `updatedAt` | timestamp | |
| `updatedBy` | string \| null | Admin user id |

---

## 8. Endpoint index

Legend: **Auth** = authentication required; **Admin** = admin role required; **Premium** = entitlement
check invoked; **Idem** = `Idempotency-Key` required; **Audited** = writes an audit record.

### Authentication `/api/auth`

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| `POST` | `/api/auth/register` | — | Creates user + virtual account + initial grant |
| `POST` | `/api/auth/login` | — | Returns access token, sets refresh cookie |
| `POST` | `/api/auth/logout` | ✔ | Revokes the current session |
| `POST` | `/api/auth/refresh` | cookie | Rotates refresh token |
| `GET` | `/api/auth/me` | ✔ | Current user |

### Market data `/api/market`

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| `GET` | `/api/market/prices` | ✔ | Batch quotes |
| `GET` | `/api/market/instruments` | ✔ | Instrument catalogue |
| `GET` | `/api/market/status` | ✔ | Provider/trading status |

### Account `/api/account`

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| `GET` | `/api/account` | ✔ | Virtual account |
| `GET` | `/api/account/balance` | ✔ | Ledger-derived balance snapshot |
| `GET` | `/api/account/ledger` | ✔ | Paginated ledger entries |

### Trading

| Method | Path | Auth | Premium | Idem | Audited |
| --- | --- | --- | --- | --- | --- |
| `POST` | `/api/orders` | ✔ | ✔ (advanced order types) | ✔ | — |
| `GET` | `/api/orders` | ✔ | — | — | — |
| `GET` | `/api/orders/{orderId}` | ✔ | — | — | — |
| `DELETE` | `/api/orders/{orderId}` | ✔ | — | — | — |
| `GET` | `/api/positions` | ✔ | — | — | — |
| `GET` | `/api/positions/{positionId}` | ✔ | — | — | — |
| `POST` | `/api/positions/{positionId}/close` | ✔ | ✔ (full close) | ✔ | — |
| `GET` | `/api/trades` | ✔ | — | — | — |

### Subscriptions

| Method | Path | Auth | Notes |
| --- | --- | --- | --- |
| `GET` | `/api/plans` | ✔ | Available plans (free only today) |
| `GET` | `/api/subscription` | ✔ | Current user's subscription |
| `GET` | `/api/entitlements` | ✔ | Resolved feature decisions |

### Administration `/api/admin` (all **Admin** + **Audited**)

| Method | Path | Idem | Notes |
| --- | --- | --- | --- |
| `GET` | `/api/admin/users` | — | Paginated/searchable |
| `GET` | `/api/admin/users/{userId}` | — | Detail incl. balance/open positions |
| `POST` | `/api/admin/users/{userId}/block` | ✔ | Requires reason |
| `POST` | `/api/admin/users/{userId}/unblock` | ✔ | Requires reason |
| `GET` | `/api/admin/events` | — | Event feed with filters |
| `GET` | `/api/admin/orders` | — | Cross-user orders |
| `GET` | `/api/admin/positions` | — | Cross-user positions |
| `GET` | `/api/admin/trades` | — | Cross-user execution history |
| `GET` | `/api/admin/trades/stats` | — | Windowed aggregates |
| `GET` | `/api/admin/system/status` | — | Dependency health |
| `GET` | `/api/admin/system/errors` | — | Redacted error log |
| `GET` | `/api/admin/feature-flags` | — | Flag inventory |
| `PATCH` | `/api/admin/feature-flags/{key}` | ✔ | Toggle/update with audit |
| `GET` | `/api/admin/actions` | — | Admin audit trail |

---

## 9. Authentication endpoints

### `POST /api/auth/register`

Creates a user, a virtual account, and the initial virtual-funds ledger transaction.

- **Auth:** none. **Rate limit:** per IP + per email (`429`), values **PROPOSED**.
- **Request**

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `email` | string | ✔ | Trimmed, lowercased, RFC 5322 syntax, ≤ 254 chars, unique |
| `password` | string | ✔ | 12–128 chars; reject known-breached/common passwords (**PROPOSED**: minimum 12, no composition rules) |
| `displayName` | string | ✔ | 1–64 chars after trim; no control characters |

```json
{ "email": "trader@example.com", "password": "correct horse battery staple", "displayName": "Trader One" }
```

- **Response `201`:** `{ "user": User }` (no tokens; the client logs in explicitly) — **PROPOSED**.
- **Errors:** `400 VALIDATION_ERROR`, `409 EMAIL_ALREADY_REGISTERED`, `429 RATE_LIMITED`,
  `503 SERVICE_UNAVAILABLE`.
- **Notes:** email existence must not be revealed by timing or wording beyond the documented `409`
  (registration is inherently enumerable; documented rather than hidden). The initial virtual balance
  amount is a configuration value, **PROPOSED — DECISION REQUIRED** (see `DATABASE.md` §3 and
  ADR-0016), and is posted as a ledger transaction, never as a mutable balance.

### `POST /api/auth/login`

- **Auth:** none. **Rate limit:** per IP + per account (`429`), with progressive delay
  (**PROPOSED**).
- **Request:** `{ "email": string, "password": string }`
- **Response `200`:** `AuthSession`; sets the refresh cookie.
- **Errors:** `400 VALIDATION_ERROR`, `401 INVALID_CREDENTIALS`, `403 ACCOUNT_BLOCKED`,
  `429 RATE_LIMITED`, `503 SERVICE_UNAVAILABLE`.
- **Notes:** `INVALID_CREDENTIALS` is identical for unknown email, wrong password, and disabled
  account within the same timing envelope; actionable states such as blocked accounts are surfaced
  only after successful credential verification. Failed attempts are logged as security events
  without passwords.

### `POST /api/auth/logout`

- **Auth:** ✔ (access token); refresh cookie optional.
- **Request:** empty body.
- **Response `200`:** `{ "loggedOut": true }`; clears the refresh cookie and revokes the session.
- **Errors:** `401 UNAUTHENTICATED`, `401 TOKEN_EXPIRED`.
- **Notes:** Safe to call repeatedly; revoking an unknown session still returns `200`. Logout is
  idempotent by design.

### `POST /api/auth/refresh`

- **Auth:** refresh cookie (no bearer token required).
- **Response `200`:** `AuthSession` with a new access token and rotated refresh cookie.
- **Errors:** `401 INVALID_TOKEN` (missing/expired/revoked/reused), `403 ACCOUNT_BLOCKED`.
- **Notes:** Refresh-token rotation with reuse detection (ADR-0005). Reuse of an already-rotated token
  revokes the whole family and writes a security audit event. A browser may call this on load; a
  rejected refresh must clear local auth state, not retry indefinitely.

### `GET /api/auth/me`

- **Auth:** ✔
- **Response `200`:** `{ "user": User }`
- **Errors:** `401 UNAUTHENTICATED`, `401 TOKEN_EXPIRED`, `403 ACCOUNT_BLOCKED`
- **Notes:** The authoritative source for "am I signed in and what may I see" on the client. Roles
  returned here are informational; the backend still enforces them.

---

## 10. Market data endpoints

### `GET /api/market/prices`

- **Auth:** ✔. **Premium:** no.
- **Query:** `instrumentIds` (repeated, ≤ 50, optional — omitted ⇒ all active instruments).
- **Response `200`:** `{ "data": MarketPrice[], "pagination": … }` — pagination present for shape
  consistency; market prices are a bounded set and `nextCursor` should be `null`.
- **Errors:** `401`, `404 NOT_FOUND` (unknown instrument id), `503 MARKET_DATA_UNAVAILABLE`,
  `503 MARKET_DATA_STALE` (only when the caller requested a single instrument and the whole snapshot
  is unusable — **PROPOSED**).
- **Notes:** `isStale` is computed server-side. The frontend must render staleness and must never
  present a stale price as live. No endpoint accepts a client-supplied price.

### `GET /api/market/instruments`

- **Auth:** ✔.
- **Query:** `status` (enum, repeatable, default `ACTIVE`), `q` (symbol prefix search), `limit`,
  `cursor`.
- **Response `200`:** `{ "data": Instrument[], "pagination": … }`
- **Errors:** `400 VALIDATION_ERROR`, `401`.
- **Notes:** Precision fields (`priceTickSize`, `quantityStepSize`, `minQuantity`, `minNotional`) are
  the source for client-side input validation. Client validation is a UX nicety; the backend
  re-validates everything.

### `GET /api/market/status`

- **Auth:** ✔. **Response `200`:** `MarketStatus`.
- **Errors:** `401`, `503 SERVICE_UNAVAILABLE`.
- **Notes:** `tradingEnabled` false must disable order entry in the UI *and* in the backend
  independently. This endpoint never exposes provider URLs, keys, or internal topology.

---

## 11. Account endpoints

### `GET /api/account`

- **Auth:** ✔
- **Response `200`:** `Account`
- **Errors:** `401`, `404 NOT_FOUND` (no account — should not happen after registration),
  `403 ACCOUNT_BLOCKED` for money-moving actions (reads remain allowed unless security policy says
  otherwise — **PROPOSED**: blocked users can read their own history but cannot trade or withdraw).
- **Notes:** Always the caller's account; there is no `?userId=` parameter on user-facing endpoints.

### `GET /api/account/balance`

- **Auth:** ✔
- **Response `200`:** `Balance`
- **Errors:** `401`, `503 MARKET_DATA_STALE` (only if `unrealizedPnl` cannot be computed; the endpoint
  must not silently substitute `0`), `503 SERVICE_UNAVAILABLE`.
- **Notes:** Derived from the ledger plus current position state on every request (or a cached
  projection with `asOf`). `Cache-Control: no-store`.

### `GET /api/account/ledger`

- **Auth:** ✔
- **Query:** `from`, `to` (on `postedAt`), `entryType` (repeatable), `referenceType`, `limit`,
  `cursor`. Sorted by `postedAt` **descending**, tie-broken by `id`.
- **Response `200`:** `{ "data": LedgerEntry[], "pagination": … }`
- **Errors:** `400 VALIDATION_ERROR`, `400 INVALID_CURSOR`, `401`.
- **Notes:** Read-only by design. There is no endpoint that mutates a balance or a ledger entry;
  administrative adjustments, when they exist, are compensating ledger transactions with audit
  records — not edits.

---

## 12. Trading endpoints

Trading semantics depend on decisions that are **not made**: position mode (ADR-0008), margin mode
(ADR-0009), sizing (ADR-0010), mark price (ADR-0011), margin policy (ADR-0012), fees (ADR-0013),
funding (ADR-0014), liquidation (ADR-0015). The contract below fixes the *shape*; where behaviour
depends on an open decision, the endpoint text says so and the behaviour must not be invented in
code.

### `POST /api/orders`

- **Auth:** ✔ **Premium:** ✔ (`orders.advanced_types` for stop/take-profit/market beyond the free
  set — **PROPOSED**) **Idem:** ✔ required.
- **Request**

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `clientOrderId` | string | ✔ | 1–36 chars, unique per user (ADR-0019) |
| `instrumentId` | string (uuid) | ✔ | Must be `ACTIVE` |
| `type` | enum | ✔ | See `Order.type` |
| `side` | enum | ✔ | `BUY` / `SELL` |
| `positionSide` | enum | conditional | Required in hedge mode; `BOTH` in one-way mode (ADR-0008) |
| `quantity` | decimal string | ✔ | > 0, multiple of `quantityStepSize`, ≥ `minQuantity` |
| `price` | decimal string | conditional | Required for `LIMIT`, `STOP_LIMIT`, `TAKE_PROFIT_LIMIT`; multiple of `priceTickSize` |
| `triggerPrice` | decimal string | conditional | Required for stop/take-profit types |
| `triggerBy` | enum | optional | Defaults per platform policy — **PROPOSED — DECISION REQUIRED** (ADR-0011) |
| `reduceOnly` | boolean | optional | Default `false` |
| `timeInForce` | enum | optional | Default `GTC` |
| `leverage` | integer | optional | 1..`maxLeverage`; required for position-opening orders — **PROPOSED** |
| `marginMode` | enum | conditional | Required once cross margin exists (ADR-0009) |
| `takeProfit` | `ProtectiveOrderConfig` | optional | See below |
| `stopLoss` | `ProtectiveOrderConfig` | optional | See below |

Example:

```json
{
  "clientOrderId": "ord-20261030-0001",
  "instrumentId": "0b8f1f2a-6a9c-4a1e-9d5e-2f7c1e4b8a90",
  "type": "LIMIT",
  "side": "BUY",
  "quantity": "0.050",
  "price": "61500.00",
  "leverage": 5,
  "timeInForce": "GTC",
  "stopLoss": { "triggerPrice": "59500.00", "triggerBy": "MARK_PRICE" }
}
```

- **Response `201`:** `Order` (with `takeProfit`/`stopLoss` as configured). Recovered retries return
  the original body with `Idempotent-Replay: true`.
- **Errors:** `400 VALIDATION_ERROR`, `401`, `403 ACCOUNT_BLOCKED`, `403 FEATURE_NOT_AVAILABLE`,
  `404 NOT_FOUND` (instrument), `409 MARKETS_CLOSED`/`MARKET_CLOSED`, `409 DUPLICATE_CLIENT_ORDER_ID`,
  `409 IDEMPOTENCY_KEY_REUSED`, `422 INSUFFICIENT_MARGIN`, `422 INVALID_LEVERAGE`,
  `422 PRECISION_VIOLATION`, `422 BELOW_MIN_NOTIONAL`, `422 RISK_LIMIT_EXCEEDED`,
  `503 MARKET_DATA_STALE`.
- **Notes:** The backend computes margin requirements, fees and validation from its own state. Any
  client-sent balance, PnL, margin or fee field is rejected as an unknown field. Order acceptance
  emits a domain event in the same transaction as the order row.

#### Trigger, take-profit and stop-loss semantics (PROPOSED — DECISION REQUIRED)

The proposed model, to be confirmed before implementation (ADR-0008, ADR-0011):

- `STOP_*`/`TAKE_PROFIT_*` orders begin in `PENDING_TRIGGER` and are not eligible to fill until the
  trigger condition is met *on the backend*, evaluated against the chosen `triggerBy` price.
- Triggered orders transition to `OPEN` (limit) or execute as market and become `FILLED`.
- `takeProfit` / `stopLoss` supplied on entry are **child orders**: `reduceOnly: true`, opposite side,
  linked to the position, owned by the same user. They appear in `GET /api/orders` with their own
  ids; the parent response exposes `resultingOrderId` once triggered.
- Whether a child protective order is cancelled automatically when the position closes, and whether
  TP/SL can be attached to an already-open position, are **PROPOSED — DECISION REQUIRED**. Until
  decided, `POST /api/positions/{positionId}/close` cancels protective orders for that position
  (documented behaviour, not a guess) and modifying TP/SL has no endpoint.
- One-cancels-the-other, trailing stops and bracket accounts are **out of scope** until explicitly
  specified.

### `GET /api/orders`

- **Auth:** ✔ **Query:** `status` (repeatable), `instrumentId`, `clientOrderId`, `from`, `to` (on
  `createdAt`), `limit`, `cursor`. Sorted `createdAt` **descending**, then `id`.
- **Response `200`:** `{ "data": Order[], "pagination": … }`
- **Errors:** `400 VALIDATION_ERROR`, `400 INVALID_CURSOR`, `401`.
- **Notes:** Returns only the caller's orders. Admin cross-user listing is a separate endpoint
  (§14). Default filter: all statuses; clients request open orders explicitly.

### `GET /api/orders/{orderId}`

- **Auth:** ✔ **Response `200`:** `Order`
- **Errors:** `401`, `404 NOT_FOUND` (including another user's order).
- **Notes:** Fills for an order are retrieved via `GET /api/trades?orderId=…`.

### `DELETE /api/orders/{orderId}`

Cancels an order. Cancellation is **not** deletion: the row and its events remain, with status
`CANCELED`.

- **Auth:** ✔ **Response `200`:** the updated `Order` (status `CANCELED`, `canceledAt` set).
- **Errors:** `401`, `404 NOT_FOUND`, `409 ORDER_NOT_CANCELABLE` (already terminal), `409` for
  trigger orders that already fired (**PROPOSED**: `ORDER_NOT_CANCELABLE` with a detail explaining
  the current status), `503 SERVICE_UNAVAILABLE`.
- **Semantics:** Cancel is a *request* resolved by the backend; a partially filled order cancels the
  remaining quantity and keeps its fills. Cancelling an already-cancelled order returns `200` with
  the current representation (**PROPOSED**, idempotent-friendly) — the alternative (`409`) is
  acceptable only if chosen explicitly. Reserving and releasing margin is a ledger transaction and
  emits events.
- **Notes:** `Idempotency-Key` is optional here because `DELETE` is naturally repeatable; the chosen
  idempotent replay behaviour above must match the implemented status codes.

### `GET /api/positions`

- **Auth:** ✔ **Query:** `status` (default `OPEN`), `instrumentId`, `limit`, `cursor`. Sorted
  `updatedAt` descending.
- **Response `200`:** `{ "data": Position[], "pagination": … }`
- **Errors:** `400`, `401`, `503 MARKET_DATA_STALE` (positions cannot be marked without prices).
- **Notes:** Authoritative open exposure. The UI must not maintain its own position ledger.

### `GET /api/positions/{positionId}`

- **Auth:** ✔ **Response `200`:** `Position`
- **Errors:** `401`, `404 NOT_FOUND`.
- **Notes:** Closed positions remain retrievable for history (`status: CLOSED`).

### `POST /api/positions/{positionId}/close`

Closes (fully) an open position at market.

- **Auth:** ✔ **Premium:** ✔ (`positions.full_close` — **PROPOSED** key) **Idem:** ✔ required.
- **Request:** `{ "reason": string | null }` (≤ 140 chars; informational only). Partial close is
  **not** part of this contract; it would be a separate, documented operation.
- **Response `200`:** the closing `Order` plus the updated `Position`:
  `{ "order": Order, "position": Position, "fill": Fill | null }`.
- **Errors:** `401`, `403 FEATURE_NOT_AVAILABLE`, `404 NOT_FOUND`, `409 POSITION_NOT_OPEN`,
  `409 IDEMPOTENCY_KEY_REUSED`, `422 ORDER_WOULD_BE_INVALID`, `503 MARKET_DATA_STALE`,
  `503 MARKET_DATA_UNAVAILABLE`.
- **Notes:** Closing realizes PnL as ledger entries, releases reserved margin, cancels protective
  orders, and emits events — all atomically. Liquidation is **not** this endpoint: it is a system
  action, produces `LIQUIDATING`/`LIQUIDATED` states, and is not user-triggerable (ADR-0015).

### `GET /api/trades`

Executions (fills) for the caller.

- **Auth:** ✔ **Query:** `orderId`, `positionId`, `instrumentId`, `from`, `to` (on `executedAt`),
  `limit`, `cursor`. Sorted `executedAt` descending, then `id`.
- **Response `200`:** `{ "data": Fill[], "pagination": … }`
- **Errors:** `400`, `400 INVALID_CURSOR`, `401`.
- **Notes:** Read-only and immutable. A trade is an execution; it is never edited to reflect a
  position change.

---

## 13. Subscription and entitlement endpoints

### `GET /api/plans`

- **Auth:** ✔ **Response `200`:** `{ "data": Plan[], "pagination": … }` (bounded set;
  `nextCursor: null`).
- **Errors:** `401`, `503 SERVICE_UNAVAILABLE`.
- **Notes:** No pricing, checkout, or billing data (ADR-0023). Today only `FREE` exists.

### `GET /api/subscription`

- **Auth:** ✔ **Response `200`:** `Subscription` for the caller.
- **Errors:** `401`, `404 NOT_FOUND` if the user has no subscription (should be created at
  registration).
- **Notes:** Subscription state does not imply feature availability by itself; resolve features
  through `/api/entitlements`.

### `GET /api/entitlements`

- **Auth:** ✔ **Response `200`:** `{ "data": Entitlement[], "pagination": … }` (bounded set).
- **Errors:** `401`, `503 SERVICE_UNAVAILABLE`.
- **Notes:** The frontend may use this to hide/disable premium actions, but the backend still
  enforces every check. A client-supplied entitlement is never accepted. During the initial phase the
  free plan allows all implemented features (ADR-0018), so denials should be impossible — a denial
  indicates either a real policy or a defect, and must be surfaced, not swallowed.

---

## 14. Administration endpoints

All endpoints in this section:

- require a valid access token **and** the admin role (`401` before `403 ADMIN_REQUIRED`);
- write an `admin_actions` audit row for mutations, and are logged for reads of sensitive data
  (**PROPOSED**: audit admin reads of user detail and events; not every list call);
- return `Cache-Control: no-store`;
- reject unknown query parameters with `400 VALIDATION_ERROR`;
- must never accept a client-asserted role, actor id, or permission.

### `GET /api/admin/users`

- **Query:** `q` (email/display name, ≥ 2 chars), `status` (repeatable), `hasOpenPositions` (bool),
  `registeredFrom` / `registeredTo`, `limit`, `cursor`. Sorted `createdAt` descending.
- **Response `200`:** `{ "data": AdminUserSummary[], "pagination": … }`
- **Errors:** `400`, `401`, `403 ADMIN_REQUIRED`, `503 SERVICE_UNAVAILABLE`.
- **Notes:** Paginated, searchable, includes balance and open counts. Balance fields are the same
  derived values as `GET /api/account/balance`, computed for the target user server-side.

### `GET /api/admin/users/{userId}`

- **Response `200`:** `AdminUserSummary` plus `positions` (open, ≤ 50) and `recentOrders` (≤ 20).
  **PROPOSED** page sizes; the UI must not assume completeness.
- **Errors:** `401`, `403 ADMIN_REQUIRED`, `404 NOT_FOUND`.
- **Notes:** Sensitive read — audited. Never returns password hashes, refresh tokens, or session
  secrets.

### `POST /api/admin/users/{userId}/block`

- **Auth:** admin. **Idem:** ✔ required. **Audited:** ✔.
- **Request:** `{ "reason": string }` (4–500 chars, required).
- **Response `200`:** `AdminUserSummary` with `status: BLOCKED`.
- **Errors:** `400 VALIDATION_ERROR`, `401`, `403 ADMIN_REQUIRED`, `403 FORBIDDEN` (self-block or
  blocking another admin — **PROPOSED**), `404 NOT_FOUND`, `409 IDEMPOTENCY_KEY_REUSED`,
  `409 CONFLICT` (already blocked — **PROPOSED**: return `200` idempotently instead; one of these must
  be chosen and documented before implementation).
- **Notes:** Blocking revokes active sessions, prevents login and money-moving actions, and **does
  not** alter the ledger, close positions, or change the subscription. Those are separate,
  explicitly-audited operations. Confirmation in the UI is mandatory (`docs/ADMIN.md` §1).

### `POST /api/admin/users/{userId}/unblock`

- **Auth:** admin. **Idem:** ✔. **Audited:** ✔.
- **Request:** `{ "reason": string }`
- **Response `200`:** `AdminUserSummary` with `status: ACTIVE`.
- **Errors:** as block; unblocking a non-blocked user is **PROPOSED** to return `200` with current
  state.
- **Notes:** Sessions are *not* resurrected: the user must log in again.

### `GET /api/admin/events`

- **Query:** `eventType` (repeatable), `userId`, `aggregateType`, `aggregateId`, `correlationId`,
  `eventId` (exact), `from` / `to` (on `occurredAt`), `limit`, `cursor`. Sorted `sequence`
  descending.
- **Response `200`:** `{ "data": EventRecord[], "pagination": … }`
- **Errors:** `400 VALIDATION_ERROR`, `400 INVALID_CURSOR`, `401`, `403 ADMIN_REQUIRED`.
- **Notes:** Distinguishes `occurredAt` from `recordedAt`; `sequence` is global consumption order and
  is not business order. Payloads are versioned and redacted; no secrets, tokens, or full request
  bodies. Filtering windows are bounded (`ARCHITECTURE.md` §5, ADR-0017).

### `GET /api/admin/orders`

- **Query:** `userId`, `instrumentId`, `status` (repeatable), `type`, `from` / `to` (on `createdAt`),
  `limit`, `cursor`. Sorted `createdAt` descending.
- **Response `200`:** `{ "data": AdminOrder[], "pagination": … }`
- **Errors:** `400`, `401`, `403 ADMIN_REQUIRED`.
- **Notes:** Read-only. Admins do **not** cancel or modify user orders through this contract; if that
  becomes a requirement it needs its own audited endpoint and a documented risk review.

### `GET /api/admin/positions`

- **Query:** `status` (default `OPEN`), `userId`, `instrumentId`, `limit`, `cursor`. Sorted
  `updatedAt` descending.
- **Response `200`:** `{ "data": AdminPosition[], "pagination": … }`
- **Errors:** `400`, `401`, `403 ADMIN_REQUIRED`, `503 MARKET_DATA_STALE`.
- **Notes:** Read-only cross-user view; no admin liquidation/close action exists in this contract.

### `GET /api/admin/trades`

Cross-user execution history (fills are immutable; this is a read-only view).

- **Query:** `userId`, `instrumentId`, `orderId`, `from` / `to` (on `executedAt`), `limit`, `cursor`.
  Sorted `executedAt` descending, then `id`.
- **Response `200`:** `{ "data": AdminFill[], "pagination": … }` where `AdminFill` is `Fill` plus
  `userId` and `userEmail`.
- **Errors:** `400 VALIDATION_ERROR`, `401`, `403 ADMIN_REQUIRED`.
- **Notes:** Read-only. Fills are never edited; corrections arrive as new ledger transactions, not
  as changed executions.

### `GET /api/admin/trades/stats`

- **Query:** `from` / `to` (required pair, both present or both absent; default **PROPOSED**: last 24h),
  `instrumentId`.
- **Response `200`:** `TradeStats`
- **Errors:** `400 VALIDATION_ERROR`, `401`, `403 ADMIN_REQUIRED`.
- **Notes:** Definitions are part of the contract: `totalVolume` = Σ `notional` of fills,
  `activeUsers` = distinct users with ≥ 1 fill in the window, `openPositions`/`openOrderCount` are
  point-in-time, not windowed. The UI must display the window.

### `GET /api/admin/system/status`

- **Response `200`:** `SystemStatus`
- **Errors:** `401`, `403 ADMIN_REQUIRED`, `503 SERVICE_UNAVAILABLE`.
- **Notes:** Reports dependency state with no credentials, hostnames, or internal addresses.

### `GET /api/admin/system/errors`

- **Query:** `severity` (repeatable), `from` / `to`, `requestId`, `correlationId`, `limit`, `cursor`.
  Sorted `occurredAt` descending.
- **Response `200`:** `{ "data": ErrorRecord[], "pagination": … }`
- **Errors:** `400`, `401`, `403 ADMIN_REQUIRED`.
- **Notes:** Messages and metadata are stored redacted at write time — redaction at read time is not
  acceptable, because the raw store and exports would leak.

### `GET /api/admin/feature-flags`

- **Response `200`:** `{ "data": FeatureFlag[], "pagination": … }` (bounded set).
- **Errors:** `401`, `403 ADMIN_REQUIRED`.
- **Notes:** Lists effective and default values so an admin can see what a missing row would mean.

### `GET /api/admin/actions`

The administrative audit trail.

- **Query:** `actorUserId`, `targetType`, `targetId`, `action` (repeatable), `outcome` (repeatable),
  `correlationId`, `from` / `to` (on `occurredAt`), `limit`, `cursor`. Sorted `occurredAt`
  descending, then `id`.
- **Response `200`:** `{ "data": AdminAction[], "pagination": … }`
- **Errors:** `400 VALIDATION_ERROR`, `401`, `403 ADMIN_REQUIRED`.
- **Notes:** Read-only, includes failed and denied attempts (not just successes), so the trail is
  evidence rather than a highlight reel. Redacted at write time (`docs/SECURITY.md` §6).

### `PATCH /api/admin/feature-flags/{key}`

- **Auth:** admin. **Idem:** ✔ required. **Audited:** ✔.
- **Request:** `{ "enabled": boolean, "reason": string }` (`reason` 4–500 chars, required). Partial
  update: any future updatable field must be documented here before implementation.
- **Response `200`:** `FeatureFlag`
- **Errors:** `400 VALIDATION_ERROR`, `401`, `403 ADMIN_REQUIRED`, `404 NOT_FOUND`,
  `409 IDEMPOTENCY_KEY_REUSED`.
- **Notes:** The audit row records actor, old value, new value, reason, timestamp, and correlation
  id. Flag changes take effect on the next evaluation; **no caching that outlives a single request**
  is permitted unless documented here.

---

## 15. Open contract questions

These must be resolved (with a `DECISIONS.md` entry) before the related endpoint is implemented:

1. **Auth/session transport** (ADR-0005): cookie refresh vs all-bearer; affects CORS, CSRF and
   `logout` semantics.
2. **Position and margin model** (ADR-0008, ADR-0009): `positionSide` and `marginMode` request fields,
   `ORDER_WOULD_BE_INVALID` conditions, and close behaviour.
3. **Sizing and notional** (ADR-0010): whether `quantity` is base units, contracts, or notional —
   currently proposed as base units with multiplier `1`.
4. **Price source** (ADR-0011): default `triggerBy`, and whether `markPrice` may be `null`.
5. **Fee and funding representation** (ADR-0013, ADR-0014): `Fill.fee` sign convention and whether
   funding appears as a ledger entry only or also as its own resource.
6. **Margin formulas** (ADR-0012): `freeMargin`, `maintenanceMargin`, `liquidationPrice`
   (including the `null` case).
7. **Liquidation exposure** (ADR-0015): whether users can see `LIQUIDATING` positions and what they
   may do with them.
8. **Cancelling terminal orders** and **block/unblock idempotency**: choose `200` (idempotent) vs
   `409` (conflict) and apply consistently.
9. **Premium feature keys** (`orders.advanced_types`, `positions.full_close`): naming and initial
   free-plan coverage (ADR-0018 policy says all allowed; keys still need approval).
10. **Initial virtual balance** and whether registration grants it atomically with account creation.
11. **Rate-limit numbers** and the response headers exposed to browsers.
12. **Real-time transport** (ADR-0021): whether polling remains the contract or streams are added.
13. **Admin read auditing** and `lastActivityAt` definition (ADR-0022).

---

## 16. Contract change log

| Version | Date | Change |
| --- | --- | --- |
| `0.1.0` | 2026-10-30 | Initial proposed contract. No endpoints implemented. |
