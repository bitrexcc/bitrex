# Database design (proposed)

**Status:** design document. No migrations have been generated and no database exists. This is the
target schema for the first implementation wave; several tables are blocked by open decisions in
[`DECISIONS.md`](DECISIONS.md) and must not be implemented until those are resolved.

PostgreSQL 16+. Conventions below apply to every table unless stated otherwise.

---

## 1. Conventions

| Concern | Convention |
| --- | --- |
| Naming | `snake_case`, plural table names, singular column names, `_at` for timestamps, `_id` for identifiers |
| Primary keys | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` (server-generated; clients never choose ids) |
| Foreign keys | Explicit, named (`fk_<table>_<column>`), `ON DELETE RESTRICT` by default. Financial and event rows are never cascade-deleted |
| Timestamps | `TIMESTAMPTZ NOT NULL` for all domain times; stored UTC; `occurred_at` = business time, `recorded_at`/`created_at` = persistence time |
| Money | `NUMERIC(38,18)` for amounts, prices, quantities, fees, rates (ADR-0007, **PROPOSED**). Never `REAL`/`DOUBLE PRECISION`/`FLOAT`. Business precision comes from `instruments`/`assets`, not from the column scale |
| Rates | `NUMERIC(38,18)` as fractions (`0.0004` = 4 bps), never percentages |
| JSON | `JSONB` for event payloads, audit metadata, and adapter config snapshots. JSON numbers are forbidden for money — decimals are serialised as strings |
| Enumerations | `TEXT` + `CHECK (status IN (…))` for small, stable sets; a lookup table when values carry attributes. PostgreSQL `ENUM` types are avoided (painful to evolve) |
| Soft deletion | Only where explicitly stated. Trading, ledger and event rows are never soft-deleted; they transition state |
| Email | `TEXT` with `CHECK (email = lower(email))` plus a unique index (case-insensitive uniqueness without relying on `citext`) |
| Identifiers from clients | `client_order_id`, `idempotency_keys.key` are client-supplied and validated for length/charset |

Scales, rounding and the exact meaning of each monetary column must be documented before the first
financial migration (ADR-0007, ADR-0013).

---

## 2. Relationships

```text
users ─1:1─ ledger_accounts (one per account_type) ─1:n─ ledger_entries ─n:1─ ledger_transactions
  │                                                                              ▲
  ├─1:n─ sessions ─1:n─ refresh_tokens                                           │
  ├─1:n─ user_roles ─n:1─ roles                                                  │
  ├─1:n─ orders ─1:n─ fills ──────ref───────────────────────────────────────────┘
  │        │   └─1:n (parent_order_id, protective children)
  ├─1:n─ positions ─1:n─ fills
  ├─1:n─ subscriptions ─n:1─ plans ─1:n─ plan_features ─n:1─ feature_flags
  └─1:n─ admin_actions (actor)

instruments ─1:n─ orders / positions / fills
events (append-only, references aggregates by type+id, not by FK)
event_consumers (projection/consumer checkpoints)
error_logs, idempotency_keys, system_settings, margin_tiers (operational)
```

`events` deliberately has **no foreign keys** to business tables: it is an immutable historical
record that must survive any future archival or schema evolution of the aggregates it describes.

---

## 3. Identity and authorization

### 3.1 `users`

**Purpose:** human accounts. Holds identity and security status only — never balances.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `email` | `text NOT NULL` | lowercased; unique |
| `password_hash` | `text NOT NULL` | Argon2id encoded string; never returned by any API; never logged |
| `display_name` | `text NOT NULL` | 1–64 chars |
| `status` | `text NOT NULL DEFAULT 'ACTIVE'` | `ACTIVE`, `BLOCKED`, `SUSPENDED` (**PROPOSED**) |
| `blocked_at` | `timestamptz NULL` | |
| `blocked_reason` | `text NULL` | admin-supplied, redacted in logs |
| `failed_login_count` | `integer NOT NULL DEFAULT 0` | reset on success |
| `last_login_at` | `timestamptz NULL` | |
| `last_active_at` | `timestamptz NULL` | authenticated activity (**PROPOSED** definition: last successful authenticated request, throttled to minute granularity) |
| `created_at` `updated_at` | `timestamptz NOT NULL DEFAULT now()` | `updated_at` maintained by trigger |
| `version` | `integer NOT NULL DEFAULT 1` | optimistic concurrency |

Indexes/constraints: `UNIQUE (email)`; `INDEX (status)`; `INDEX (created_at DESC)`;
`INDEX (last_active_at DESC)`. Status is orthogonal to subscription (ADR-0018): blocking never touches
`subscriptions`.

Immutability: no deletion. Blocking is a status transition with audit.

### 3.2 `roles` and `user_roles`

**Purpose:** durable authorization grants. Roles are not entitlements and not plan features.

`roles`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `code` | `text NOT NULL` | `USER`, `ADMIN` (unique) |
| `description` | `text NOT NULL` | |
| `created_at` | `timestamptz NOT NULL` | |

`user_roles`

| Column | Type | Notes |
| --- | --- | --- |
| `user_id` | `uuid NOT NULL` FK → `users(id)` | |
| `role_id` | `uuid NOT NULL` FK → `roles(id)` | |
| `granted_at` | `timestamptz NOT NULL DEFAULT now()` | |
| `granted_by` | `uuid NULL` FK → `users(id)` | null for seeded/bootstrap grants |
| `revoked_at` | `timestamptz NULL` | soft revoke keeps history |
| | PK `(user_id, role_id)` | one active row per pair; re-grant restores |

Indexes: `INDEX (role_id) WHERE revoked_at IS NULL`.

Provisioning: admin grants are seeded/migrated or issued by an explicit CLI, never by an endpoint
(ADR-0022, **DECISION REQUIRED**). Every grant/revoke writes `admin_actions`.

### 3.3 `sessions` and `refresh_tokens`

Implements the proposed model in ADR-0005 (**PROPOSED — DECISION REQUIRED**). If a stateless-session
decision is made, these tables change before implementation.

`sessions` — one row per login/device.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `user_id` | `uuid NOT NULL` FK → `users(id)` | |
| `user_agent` / `ip_hash` | `text NULL` | UA truncated; IP stored hashed + truncated (privacy) |
| `created_at` | `timestamptz NOT NULL` | |
| `last_used_at` | `timestamptz NOT NULL` | |
| `expires_at` | `timestamptz NOT NULL` | absolute session lifetime |
| `revoked_at` | `timestamptz NULL` | logout, reuse detection, admin block |

`refresh_tokens` — rotation chain, one row per issued token.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `session_id` | `uuid NOT NULL` FK → `sessions(id)` | |
| `token_hash` | `text NOT NULL` | SHA-256 of the opaque token; the token itself is never stored |
| `issued_at` `expires_at` | `timestamptz NOT NULL` | |
| `used_at` | `timestamptz NULL` | set on rotation; reuse after this ⇒ revoke family |
| `revoked_at` | `timestamptz NULL` | |
| `replaced_by_id` | `uuid NULL` FK → `refresh_tokens(id)` | rotation link |

Indexes: `UNIQUE (token_hash)`; `INDEX (session_id)`; `INDEX (expires_at)`.
Immutability: rows are only marked used/revoked; never deleted before the retention window.

---

## 4. Virtual funds and accounting

### 4.1 `ledger_accounts`

**Purpose:** accounts that receive postings. Per-user and per-system, typed by purpose.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `owner_type` | `text NOT NULL` | `USER` or `SYSTEM` |
| `user_id` | `uuid NULL` FK → `users(id)` | required when `owner_type='USER'`, null for system |
| `account_type` | `text NOT NULL` | `COLLATERAL`, `RESERVED_MARGIN`, `REALIZED_PNL` (user); `SYSTEM:VIRTUAL_MINT`, `SYSTEM:FEE_POOL`, `SYSTEM:INSURANCE_FUND`, `SYSTEM:FUNDING_CLEARING` (system) |
| `asset` | `text NOT NULL` | settlement asset, e.g. `USDT` |
| `label` | `text NULL` | human label for system accounts |
| `created_at` | `timestamptz NOT NULL` | |
| `is_active` | `boolean NOT NULL DEFAULT true` | closing an account is a policy action, not deletion |

Constraints: `UNIQUE (owner_type, user_id, account_type, asset)`;
`CHECK ((owner_type = 'USER' AND user_id IS NOT NULL) OR (owner_type = 'SYSTEM' AND user_id IS NULL))`.
Indexes: `INDEX (user_id)`.

Immutability: accounts are never deleted; balances never stored here (see §4.4).

### 4.2 `ledger_transactions`

**Purpose:** one atomic posting set. Enforces that every financial event balances.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `transaction_type` | `text NOT NULL` | `INITIAL_GRANT`, `MARGIN_RESERVE`, `MARGIN_RELEASE`, `REALIZED_PNL`, `FEE`, `FUNDING`, `LIQUIDATION`, `CORRECTION`, `ADMIN_ADJUSTMENT` |
| `asset` | `text NOT NULL` | |
| `reference_type` / `reference_id` | `text NULL` / `uuid NULL` | `ORDER`, `TRADE`, `POSITION`, `FUNDING_ROUND`, `ADMIN_ACTION` |
| `description` | `text NULL` | no secrets, no PII beyond ids |
| `occurred_at` | `timestamptz NOT NULL` | business time |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` | persistence time |
| `correlation_id` | `uuid NULL` | links to events/audit |
| `idempotency_key` | `text NULL` | prevents duplicate posting of the same economic event |

Constraints: `UNIQUE (idempotency_key) WHERE idempotency_key IS NOT NULL`;
`INDEX (occurred_at DESC)`; `INDEX (reference_type, reference_id)`.

Invariant (enforced by a deferred constraint trigger at commit): for each `transaction_id`, the sum of
`ledger_entries.amount` is exactly `0` for the same asset.

### 4.3 `ledger_entries`

**Purpose:** the append-only, double-entry accounting record. The accounting source of truth.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | monotonic tiebreaker with `posted_at` |
| `transaction_id` | `uuid NOT NULL` FK → `ledger_transactions(id)` | |
| `account_id` | `uuid NOT NULL` FK → `ledger_accounts(id)` | |
| `entry_type` | `text NOT NULL` | `INITIAL_GRANT`, `MARGIN_RESERVE`, `MARGIN_RELEASE`, `REALIZED_PNL`, `MAKER_FEE`, `TAKER_FEE`, `FUNDING_PAYMENT`, `FUNDING_RECEIPT`, `LIQUIDATION_PENALTY`, `INSURANCE_COVER`, `CORRECTION` |
| `amount` | `NUMERIC(38,18) NOT NULL` | signed; positive credits the account, negative debits |
| `asset` | `text NOT NULL` | must match the transaction's asset |
| `reference_type` / `reference_id` | `text NULL` / `uuid NULL` | order/trade/position/funding round |
| `posted_at` | `timestamptz NOT NULL` | immutable posting time |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` | |
| `sequence` | `bigint GENERATED ALWAYS AS IDENTITY` | global ordering for rebuilds |

Constraints: `CHECK (amount <> 0)`; `INDEX (account_id, posted_at, id)`;
`INDEX (transaction_id)`; `INDEX (reference_type, reference_id)`.

Immutability: **`UPDATE` and `DELETE` are forbidden.** Enforcement is layered:

1. application never issues them (repository exposes append/read only);
2. the runtime DB role has `INSERT`/`SELECT` on `ledger_entries` but not `UPDATE`/`DELETE`;
3. a `BEFORE UPDATE OR DELETE` trigger raises an exception as a second line of defence.

Corrections are new `ledger_transactions` of type `CORRECTION` with compensating `ledger_entries` and a
required reason in `admin_actions`. Posted history is never edited, even by an admin.

### 4.4 `ledger_balances` (projection)

**Purpose:** fast balance reads. Rebuildable, never authoritative.

| Column | Type | Notes |
| --- | --- | --- |
| `account_id` | `uuid` PK FK → `ledger_accounts(id)` | |
| `balance` | `NUMERIC(38,18) NOT NULL DEFAULT 0` | Σ entries for the account |
| `entry_count` | `bigint NOT NULL DEFAULT 0` | |
| `last_entry_id` | `uuid NULL` | rebuild/incremental anchor |
| `updated_at` | `timestamptz NOT NULL` | |

Rebuild procedure: for each account, `SUM(amount)` over `ledger_entries` ordered by
`(posted_at, id)` or replayed by `sequence`. A rebuild must reproduce the projection exactly; a
mismatch is a P0 incident. The projection is maintained in the same transaction as the entries
(`IUnitOfWork`), and must be verifiable by a job that compares it with the ledger.

### 4.5 Accounting semantics (must not be ambiguous)

| Concept | Representation |
| --- | --- |
| Initial virtual balance | `INITIAL_GRANT` transaction: credit user `COLLATERAL`, debit `SYSTEM:VIRTUAL_MINT`. Amount is configuration (**PROPOSED — DECISION REQUIRED**) |
| Reserved margin | `MARGIN_RESERVE`: debit `COLLATERAL`, credit `RESERVED_MARGIN` (same user, same asset) |
| Released margin | `MARGIN_RELEASE`: debit `RESERVED_MARGIN`, credit `COLLATERAL` |
| Realized PnL | `REALIZED_PNL` transaction on close: credit/debit `COLLATERAL` against `SYSTEM:VIRTUAL_MINT` (a simulated counterparty, not a real pool) |
| Fees | `FEE` transaction: debit `COLLATERAL`, credit `SYSTEM:FEE_POOL` |
| Funding payments | `FUNDING`: payer debit `COLLATERAL` → `SYSTEM:FUNDING_CLEARING` → receiver credit `COLLATERAL`; the clearing account nets to zero per round |
| Liquidation | `LIQUIDATION`: penalty to `SYSTEM:FEE_POOL`; negative equity covered from `SYSTEM:INSURANCE_FUND`; residual positive equity returned to `COLLATERAL` |
| Unrealized PnL | **No ledger entry exists.** Computed from open positions × mark price and reported separately |

Equity is a read-time formula, never a column:

```text
equity = Σ(COLLATERAL) + Σ(RESERVED_MARGIN) + unrealized_pnl
```

Do not add unrealized PnL into `COLLATERAL` and do not store `equity` in a table. A derived
`account_equity_snapshots` table is **not** part of this design; if one is added for analytics it must
be explicitly marked non-authoritative.

---

## 5. Trading

### 5.1 `instruments`

**Purpose:** tradable contract definitions and precision/risk configuration.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `symbol` | `text NOT NULL` | `BTCUSDT`, unique |
| `base_asset` / `quote_asset` | `text NOT NULL` | |
| `contract_type` | `text NOT NULL DEFAULT 'PERPETUAL'` | |
| `status` | `text NOT NULL DEFAULT 'ACTIVE'` | `ACTIVE`, `SUSPENDED`, `DELISTED` |
| `price_tick_size` | `NUMERIC(38,18) NOT NULL` | > 0 |
| `quantity_step_size` | `NUMERIC(38,18) NOT NULL` | > 0 |
| `min_quantity` | `NUMERIC(38,18) NOT NULL` | |
| `min_notional` | `NUMERIC(38,18) NOT NULL` | |
| `max_leverage` | `integer NOT NULL` | |
| `contract_multiplier` | `NUMERIC(38,18) NOT NULL DEFAULT 1` | ADR-0010 (**DECISION REQUIRED**) |
| `maintenance_margin_rate` | `NUMERIC(38,18) NULL` | used only if tiers are not adopted (ADR-0012) |
| `maker_fee_rate` / `taker_fee_rate` | `NUMERIC(38,18) NULL` | only after ADR-0013 |
| `created_at` `updated_at` | `timestamptz NOT NULL` | |
| `metadata` | `jsonb NOT NULL DEFAULT '{}'` | provider mapping, never secrets |

Indexes: `UNIQUE (symbol)`; `INDEX (status)`.

Immutability: precision and risk fields are append-only in effect — changes require a new
configuration row or an audited update that preserves history. Existing orders/fills retain the
precision snapshot they were validated against.

### 5.2 `orders`

**Purpose:** user intent. Never an execution, never exposure.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `user_id` | `uuid NOT NULL` FK → `users(id)` | |
| `instrument_id` | `uuid NOT NULL` FK → `instruments(id)` | |
| `client_order_id` | `text NULL` | client idempotency handle; unique per user |
| `parent_order_id` | `uuid NULL` FK → `orders(id)` | set for attached TP/SL child orders |
| `position_id` | `uuid NULL` FK → `positions(id)` | protective orders reference their position |
| `type` | `text NOT NULL` | `MARKET`, `LIMIT`, `STOP_MARKET`, `STOP_LIMIT`, `TAKE_PROFIT_MARKET`, `TAKE_PROFIT_LIMIT` |
| `side` | `text NOT NULL` | `BUY`, `SELL` |
| `position_side` | `text NOT NULL DEFAULT 'BOTH'` | `LONG`, `SHORT`, `BOTH`; final semantics per ADR-0008 |
| `status` | `text NOT NULL DEFAULT 'PENDING_TRIGGER'` | `PENDING_TRIGGER`, `OPEN`, `PARTIALLY_FILLED`, `FILLED`, `CANCELED`, `REJECTED`, `EXPIRED` |
| `price` | `NUMERIC(38,18) NULL` | null for market orders |
| `trigger_price` | `NUMERIC(38,18) NULL` | required for stop/TP |
| `trigger_by` | `text NULL` | `MARK_PRICE`, `LAST_PRICE` (ADR-0011) |
| `quantity` | `NUMERIC(38,18) NOT NULL` | > 0 |
| `filled_quantity` | `NUMERIC(38,18) NOT NULL DEFAULT 0` | |
| `average_fill_price` | `NUMERIC(38,18) NULL` | |
| `reduce_only` | `boolean NOT NULL DEFAULT false` | |
| `time_in_force` | `text NOT NULL DEFAULT 'GTC'` | |
| `leverage` | `integer NULL` | |
| `margin_mode` | `text NULL` | `ISOLATED`, `CROSS` (ADR-0009) |
| `rejection_reason` | `text NULL` | stable code, never a stack trace |
| `created_at` `updated_at` | `timestamptz NOT NULL` | |
| `triggered_at` `canceled_at` `filled_at` | `timestamptz NULL` | |
| `version` | `integer NOT NULL DEFAULT 1` | optimistic concurrency |

Constraints and indexes:
`UNIQUE (user_id, client_order_id) WHERE client_order_id IS NOT NULL`;
`INDEX (user_id, created_at DESC)`; `INDEX (status, updated_at DESC)` where status is open;
`INDEX (instrument_id, created_at DESC)`; `INDEX (position_id)`;
`CHECK (quantity > 0 AND filled_quantity >= 0 AND filled_quantity <= quantity)`;
`CHECK (price IS NULL OR price > 0)`; `CHECK (trigger_price IS NULL OR trigger_price > 0)`.

Immutability: never deleted. Fills change `filled_quantity`; terminal states are final. An
`order_status_history` table is **not** included — the `events` log carries transitions — but adding
one for query convenience is allowed if it is explicitly derived.

### 5.3 `positions`

**Purpose:** net exposure per user/instrument (mode-dependent).

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `user_id` | `uuid NOT NULL` FK → `users(id)` | |
| `instrument_id` | `uuid NOT NULL` FK → `instruments(id)` | |
| `side` | `text NOT NULL` | `LONG`, `SHORT` |
| `status` | `text NOT NULL DEFAULT 'OPEN'` | `OPEN`, `CLOSED`, `LIQUIDATING`, `LIQUIDATED` |
| `quantity` | `NUMERIC(38,18) NOT NULL` | remaining open size |
| `entry_price` | `NUMERIC(38,18) NOT NULL` | VWAP of opening fills |
| `leverage` | `integer NOT NULL` | |
| `margin_mode` | `text NOT NULL` | `ISOLATED`, `CROSS` (ADR-0009) |
| `isolated_margin` | `NUMERIC(38,18) NULL` | null in cross mode; mirrors `RESERVED_MARGIN` |
| `liquidation_price` | `NUMERIC(38,18) NULL` | policy-dependent (ADR-0012) |
| `realized_pnl` | `NUMERIC(38,18) NOT NULL DEFAULT 0` | cumulative for the position |
| `open_order_margin` | `NUMERIC(38,18) NOT NULL DEFAULT 0` | margin held for pending reduce orders |
| `opened_at` | `timestamptz NOT NULL` | |
| `updated_at` | `timestamptz NOT NULL` | |
| `closed_at` | `timestamptz NULL` | |
| `version` | `integer NOT NULL DEFAULT 1` | optimistic concurrency |

Constraints: one open position per user+instrument under the proposed one-way model —
`CREATE UNIQUE INDEX one_open_position_per_instrument ON positions (user_id, instrument_id) WHERE status IN ('OPEN','LIQUIDATING')`.
If hedge mode is chosen (ADR-0008), the unique key becomes
`(user_id, instrument_id, side, position_mode)`; both variants remain documented until decided.

Indexes: `INDEX (user_id, status)`; `INDEX (instrument_id, status)`; `INDEX (updated_at DESC)`.

Unrealized PnL and maintenance margin are **not** columns: they depend on the current mark price and
the risk policy. `realized_pnl` is advisory bookkeeping; the authoritative realized amounts are the
ledger entries (`REALIZED_PNL`).

### 5.4 `fills`

**Purpose:** executions. An order may produce many fills; a fill is immutable.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `order_id` | `uuid NOT NULL` FK → `orders(id)` | |
| `user_id` | `uuid NOT NULL` FK → `users(id)` | denormalised for query and ownership checks |
| `instrument_id` | `uuid NOT NULL` FK → `instruments(id)` | |
| `position_id` | `uuid NULL` FK → `positions(id)` | null for fills that close without a position row (mode-dependent) |
| `side` | `text NOT NULL` | `BUY`, `SELL` |
| `price` | `NUMERIC(38,18) NOT NULL` | > 0 |
| `quantity` | `NUMERIC(38,18) NOT NULL` | > 0 |
| `notional` | `NUMERIC(38,18) NOT NULL` | stored product under the snapshot multiplier |
| `fee` | `NUMERIC(38,18) NOT NULL DEFAULT 0` | non-negative absolute amount (**PROPOSED**) |
| `fee_asset` | `text NOT NULL` | |
| `fee_rate` | `NUMERIC(38,18) NOT NULL` | effective rate |
| `liquidity_role` | `text NOT NULL` | `MAKER`, `TAKER` |
| `realized_pnl` | `NUMERIC(38,18) NULL` | null when opening |
| `ledger_transaction_id` | `uuid NULL` FK → `ledger_transactions(id)` | fee/realization posting |
| `executed_at` | `timestamptz NOT NULL` | business time |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` | |
| `idempotency_key` | `text NULL` | prevents double-booked executions from retries |

Constraints: `UNIQUE (idempotency_key) WHERE idempotency_key IS NOT NULL`;
`INDEX (user_id, executed_at DESC)`; `INDEX (order_id)`; `INDEX (position_id)`;
`INDEX (instrument_id, executed_at DESC)`; `CHECK (quantity > 0 AND price > 0)`.

Immutability: append-only. `UPDATE`/`DELETE` blocked by privileges and trigger, same as the ledger.
Corrections are compensating ledger entries plus, if necessary, a new fill with an explicit reason —
never an edited historical fill.

---

## 6. Subscription and feature management

### 6.1 `plans`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `code` | `text NOT NULL` | `FREE` initially; unique |
| `name` | `text NOT NULL` | |
| `description` | `text NULL` | |
| `is_default` | `boolean NOT NULL DEFAULT false` | exactly one default (partial unique index) |
| `is_active` | `boolean NOT NULL DEFAULT true` | |
| `created_at` `updated_at` | `timestamptz NOT NULL` | |

No price or billing columns: billing is out of scope (ADR-0023).

### 6.2 `feature_flags`

| Column | Type | Notes |
| --- | --- | --- |
| `key` | `text` PK | namespaced, e.g. `trading.stop_orders` |
| `description` | `text NOT NULL` | |
| `default_enabled` | `boolean NOT NULL` | safe default when unreadable |
| `enabled` | `boolean NOT NULL` | effective value |
| `created_at` `updated_at` | `timestamptz NOT NULL` | |
| `updated_by` | `uuid NULL` FK → `users(id)` | |

Every change is audited in `admin_actions` (old value, new value, reason). Flags are never read from
environment variables for product behaviour (ADR-0018).

### 6.3 `plan_features`

| Column | Type | Notes |
| --- | --- | --- |
| `plan_id` | `uuid NOT NULL` FK → `plans(id)` | |
| `feature_key` | `text NOT NULL` FK → `feature_flags(key)` | |
| `limit_value` | `NUMERIC(38,18) NULL` | e.g. max concurrent orders |
| `limit_unit` | `text NULL` | e.g. `ORDERS` |
| | PK `(plan_id, feature_key)` | |

Initial policy: `FREE` is granted every implemented feature key (ADR-0018). The row set is the policy;
there is no code-level allowlist.

### 6.4 `subscriptions`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `user_id` | `uuid NOT NULL` FK → `users(id)` | |
| `plan_id` | `uuid NOT NULL` FK → `plans(id)` | |
| `status` | `text NOT NULL` | `ACTIVE`, `CANCELED`, `EXPIRED` (**PROPOSED**) |
| `started_at` | `timestamptz NOT NULL` | |
| `current_period_end` | `timestamptz NULL` | null for free |
| `canceled_at` | `timestamptz NULL` | |
| `created_at` `updated_at` | `timestamptz NOT NULL` | |

Constraint: at most one `ACTIVE` subscription per user —
`CREATE UNIQUE INDEX one_active_subscription ON subscriptions (user_id) WHERE status = 'ACTIVE'`.

**Distinctions that must never blur:**

| Concept | Table | Answers |
| --- | --- | --- |
| Subscription state | `subscriptions` | Is there a paid/assigned plan, and is it current? |
| Plan entitlement | `plan_features` | Which feature keys does that plan grant? |
| Feature flag | `feature_flags` | Is the capability switched on operationally? |
| Account security status | `users.status` | May this account act at all? |

Feature flags are not subscriptions, and account status is not a plan.

---

## 7. Event log

### 7.1 `events`

**Purpose:** append-only record of business state transitions.

| Column | Type | Notes |
| --- | --- | --- |
| `event_id` | `uuid` PK | consumer dedup key |
| `sequence` | `bigint GENERATED ALWAYS AS IDENTITY` | global consumption order; gap-tolerant; not business order |
| `event_type` | `text NOT NULL` | `order.accepted.v1` |
| `schema_version` | `integer NOT NULL` | payload shape version |
| `aggregate_type` | `text NOT NULL` | `ORDER`, `POSITION`, `ACCOUNT`, `USER`, `FEATURE_FLAG` |
| `aggregate_id` | `uuid NOT NULL` | |
| `aggregate_version` | `integer NOT NULL` | monotonic per aggregate; optimistic guard |
| `user_id` | `uuid NULL` | subject/actor where applicable |
| `occurred_at` | `timestamptz NOT NULL` | business time |
| `recorded_at` | `timestamptz NOT NULL DEFAULT now()` | persistence time |
| `correlation_id` | `uuid NULL` | one request/orchestration |
| `causation_id` | `uuid NULL` | causing `event_id` or command id |
| `idempotency_key` | `text NULL` | dedup for externally triggered events |
| `payload` | `jsonb NOT NULL` | versioned; decimals as strings; no secrets |

Constraints and indexes:
`UNIQUE (aggregate_type, aggregate_id, aggregate_version)`;
`UNIQUE (idempotency_key) WHERE idempotency_key IS NOT NULL`;
`INDEX (sequence)`; `INDEX (aggregate_type, aggregate_id, aggregate_version)`;
`INDEX (event_type, occurred_at DESC)`; `INDEX (user_id, occurred_at DESC)`;
`INDEX (correlation_id)`; optionally `GIN (payload jsonb_path_ops)` for targeted admin queries.

Append-only enforcement: `INSERT`/`SELECT` privileges only (no `UPDATE`/`DELETE` on the runtime role),
plus a `BEFORE UPDATE OR DELETE` trigger raising an exception. Retention/archival, if ever needed, is
a separate audited process — not a delete.

### 7.2 `event_consumers`

**Purpose:** projection checkpoints and dedup for asynchronous consumers.

| Column | Type | Notes |
| --- | --- | --- |
| `consumer_name` | `text` PK | e.g. `ledger_balance_projection` |
| `last_sequence` | `bigint NOT NULL DEFAULT 0` | resume point |
| `updated_at` | `timestamptz NOT NULL` | |
| `last_error` | `text NULL` | redacted |
| `processed_event_ids` | — | **not** stored here; dedup uses a dedicated table or the consumer's own unique constraints |

Ordering guarantee: per-aggregate order is guaranteed by `aggregate_version`; global order by
`sequence` is a consumption heuristic. Replay is bounded by recorded external inputs, not by the
table alone (ADR-0017).

---

## 8. Administration and operations

### 8.1 `admin_actions`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `actor_user_id` | `uuid NULL` FK → `users(id)` | null only for system/CLI bootstrap actions |
| `actor_email` | `text NULL` | snapshot at action time |
| `action` | `text NOT NULL` | `user.block`, `user.unblock`, `feature_flag.update` |
| `target_type` / `target_id` | `text NOT NULL` / `uuid NULL` | |
| `outcome` | `text NOT NULL` | `SUCCESS`, `FAILURE`, `DENIED` |
| `reason` | `text NULL` | operator justification, redacted |
| `metadata` | `jsonb NOT NULL DEFAULT '{}'` | old/new values, request id; **no secrets** |
| `correlation_id` | `uuid NULL` | |
| `occurred_at` / `recorded_at` | `timestamptz NOT NULL` | |

Indexes: `INDEX (actor_user_id, occurred_at DESC)`; `INDEX (target_type, target_id, occurred_at DESC)`;
`INDEX (action, occurred_at DESC)`; `INDEX (correlation_id)`.

Immutability: append-only. A failed or denied attempt is recorded too — the audit trail is evidence.

### 8.2 `error_logs`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `severity` | `text NOT NULL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `message` | `text NOT NULL` | **redacted at write time** |
| `error_code` | `text NULL` | API error code |
| `request_id` / `correlation_id` | `text NULL` / `uuid NULL` | |
| `user_id` | `uuid NULL` | included only when non-sensitive |
| `metadata` | `jsonb NOT NULL DEFAULT '{}'` | redacted; no bodies, headers, tokens |
| `occurred_at` | `timestamptz NOT NULL` | |
| `source` | `text NULL` | module/worker identifier |

Indexes: `INDEX (severity, occurred_at DESC)`; `INDEX (occurred_at DESC)`; `INDEX (correlation_id)`.
Retention is a documented policy, not an accidental growth problem (**PROPOSED**: 30 days for
`ERROR`, 7 days for `DEBUG`/`INFO`). No stack traces containing locals or secrets.

### 8.3 `idempotency_keys`

| Column | Type | Notes |
| --- | --- | --- |
| `id` | `uuid` PK | |
| `user_id` | `uuid NOT NULL` FK → `users(id)` | scope |
| `route` | `text NOT NULL` | endpoint identifier |
| `key` | `text NOT NULL` | client header value |
| `request_hash` | `text NOT NULL` | SHA-256 of the canonical request |
| `status_code` | `integer NOT NULL` | stored response status |
| `response_body` | `jsonb NULL` | stored response (redacted of anything sensitive) |
| `created_at` | `timestamptz NOT NULL` | |
| `expires_at` | `timestamptz NOT NULL` | retention |

Constraint: `UNIQUE (user_id, route, key)`; `INDEX (expires_at)` for cleanup. Cleanup is a scheduled,
audited job, not an on-request delete.

### 8.4 `system_settings` (operational, **PROPOSED**)

Key/value configuration that must not be an environment-variable-only decision at runtime:
initial virtual grant amount, trading kill switch, staleness thresholds. Columns: `key text PK`,
`value jsonb NOT NULL`, `description text NOT NULL`, `updated_at timestamptz`, `updated_by uuid NULL`.
Changes are audited. Secrets never live here — they belong in the secret store, not the database.

### 8.5 `margin_tiers` (only if ADR-0012 adopts tiers)

`instrument_id uuid FK`, `tier integer`, `max_notional NUMERIC(38,18)`, `maintenance_margin_rate
NUMERIC(38,18)`, `maintenance_amount NUMERIC(38,18)`; PK `(instrument_id, tier)`; contiguous tiers
validated by a constraint trigger or by the application with a test.

---

## 9. Transactions, concurrency, and idempotency

### Transaction boundaries

| Operation | One transaction contains |
| --- | --- |
| Register | `users` row, default subscription, `ledger_accounts`, `INITIAL_GRANT` transaction + entries + balance projection, `events` rows |
| Place order | margin validation, `MARGIN_RESERVE` ledger transaction, `orders` row, `events` |
| Fill | `fills` row, order status/quantity update, position open/increase, fee ledger transaction, `events` |
| Close position | closing fill, position status/realized PnL, `REALIZED_PNL` + `MARGIN_RELEASE` transactions, cancel protective orders, `events` |
| Cancel order | order status, margin release if reserved, `events` |
| Block user | `users.status`, session revocation, `admin_actions`, `events` |
| Flag change | `feature_flags` update, `admin_actions`, `events` |

No transaction spans an external network call. Market-data snapshots are fetched before the
transaction opens and are recorded with the operation.

### Concurrency control

- Optimistic concurrency via `version` on `users`, `orders`, `positions`; a conflicting update fails
  the transaction and is retried by the application (never silently merged).
- Ledger appends take `SELECT … FOR UPDATE` on the affected `ledger_accounts` rows in a deterministic
  order (sorted by account id) to prevent deadlocks and lost updates on the projection.
- `aggregate_version` uniqueness turns concurrent writers into a detectable conflict.
- Funding rounds, liquidation sweeps and other batch jobs take a PostgreSQL advisory lock so two
  workers cannot double-apply a round.
- Isolation: `READ COMMITTED` by default; `SERIALIZABLE` for money-moving paths if retry handling is
  implemented and tested (a documented choice, not an accident).

### Idempotency

Three layers, all required: `Idempotency-Key` (`idempotency_keys` table, ADR-0019),
`orders.client_order_id` uniqueness, and `ledger_transactions.idempotency_key` uniqueness. Retries
must be safe at every layer, because a network failure can occur after commit but before the response
reaches the client.

---

## 10. Migrations

- Alembic, one linear history, generated against PostgreSQL (never SQLite). Migrations are reviewed
  like code and committed with the feature that needs them.
- Forward-only: applied migrations are never edited. Destructive operations need an explicit
  two-step migration (add/backfill/switch/drop) with a documented rollback plan.
- No migration for this document. The first migration will be authored when the first persistence
  feature is implemented, and must cover only the tables that feature needs.
- Data fixtures (roles, default plan, feature flags) are seeded by an idempotent script/CLI, audited,
  and safe to re-run.
- Financial tables are created with their immutability triggers, grants, and the zero-sum constraint
  in the same migration as the tables — never "hardened later".

---

## 11. Open decisions affecting this schema

| Decision | Affects |
| --- | --- |
| ADR-0005 auth strategy | `sessions`, `refresh_tokens` |
| ADR-0007 precision | every `NUMERIC` scale, rounding columns |
| ADR-0008 position mode | `positions` unique key, `orders.position_side`, close semantics |
| ADR-0009 margin mode | `positions.margin_mode`, `isolated_margin`, requirements |
| ADR-0010 contract sizing | `instruments.contract_multiplier`, `fills.notional` |
| ADR-0011 price source | `orders.trigger_by`, price snapshot columns, liquidation inputs |
| ADR-0012 margin policy | `margin_tiers`, `positions.liquidation_price`, `maintenance_margin` |
| ADR-0013 fees | `fills.fee*`, fee ledger entries |
| ADR-0014 funding | funding tables (not yet specified), ledger entries |
| ADR-0015 liquidation | position statuses, insurance fund postings, liquidation events |
| ADR-0019 idempotency | `idempotency_keys` retention and response storage |
| ADR-0022 admin provisioning | `user_roles` seeding and CLI |
