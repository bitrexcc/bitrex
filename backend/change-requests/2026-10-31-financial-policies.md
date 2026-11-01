# Change request: financial policies and numeric defaults

- **Requester:** Person A (backend)
- **Date:** 2026-10-31
- **Affected contract:** `docs/API.md` §7.2–§7.5 (money representation, balance, order, position and
  fill schemas), §11 (account/ledger), §12 (orders/positions), §14 (admin stats);
  `docs/DATABASE.md` (numeric scales, ledger accounts); `docs/DECISIONS.md` (ADR-0007, 0008, 0009,
  0010, 0011, 0014, 0015, 0018, 0020, 0022)
- **Decision needed by:** 2026-11-08
- **Status:** PROPOSED — DECISION REQUIRED

## Current documented behaviour

`docs/API.md` fixes shapes, statuses, pagination and error codes but deliberately leaves several
numeric and modelling choices undefined. The following are **not** stated anywhere in the contract:

1. Decimal scale and rounding mode for amounts, fees, PnL, margin and rates; whether prices are
   quantised to the instrument tick and quantities floored to the step size.
2. Contract type, contract multiplier, one-way vs hedge position model, isolated vs cross margin.
3. The initial-margin and maintenance-margin formulas, and the liquidation condition/price formula.
4. Slippage model for market orders, and the rule for when a resting limit order fills.
5. Fee basis points, which side of the trade pays, and which ledger account receives fees.
6. The counterparty account for realized PnL, and the insurance-fund behaviour on a negative
   liquidation settlement.
7. The initial virtual grant: amount, asset, timing, and whether it is posted once per user.
8. The `Idempotency-Key` format and replay/conflict semantics.
9. Whether blocking a user revokes live sessions, and whether refused admin actions are audited.
10. Refresh-token reuse behaviour (does reuse revoke the family?).
11. Ordering of the admin event feed and the limits of replay determinism.

`docs/API.md` §on money states values are decimal strings, but not their scale.

## Proposed change

The backend cannot execute without choosing values, so the implementation uses the defaults below.
They are applied consistently on both sides of the API boundary and must be confirmed or replaced by
the maintainers before they are treated as an agreed contract.

### 1. Money representation and rounding

| Rule | Proposed value | Where enforced |
| --- | --- | --- |
| Scale for amounts, fees, PnL, margin | 8 decimal places, `ROUND_HALF_UP` | `domain/money.py` |
| Scale for rates | 8 decimal places, `ROUND_HALF_UP` | `domain/money.py` |
| Price grid | instrument `price_tick_size`, nearest, half up | `domain/money.py` |
| Quantity grid | instrument `quantity_step_size`, **rounded down** | `domain/money.py` |
| Wire format | fixed-scale decimal **strings**; floats rejected at parse time | presentation schemas |

Consequence for the frontend: prices arrive quantised to the instrument tick (e.g. `"65032.50"`), not
to 8 dp. Quantities are never rounded up, so a client never receives more exposure than it asked for.

### 2. Contract model

| Rule | Proposed value |
| --- | --- |
| Contract type | Linear perpetual, `contract_multiplier = 1` |
| Position model | One-way: at most one open position per user + instrument |
| Margin | Isolated, per position |
| Initial margin | `notional / leverage`, quantised to 8 dp |
| Maintenance margin | `notional × maintenance_margin_rate` (instrument, seeded `0.005`) |
| Liquidation | `equity(position) ≤ maintenance_margin`; static liquidation price `entry × (1 ∓ 1/leverage ± mmr)` |
| Leverage bounds | `1 … instrument.max_leverage` (seeded 20); free plan grants all implemented features (ADR-0018) |

### 3. Execution, fees and settlement

| Rule | Proposed value |
| --- | --- |
| Market fill price | last price ± `slippage_bps` (default 5 bps), quantised to tick |
| Limit fill | a resting order fills when the market crosses its limit price |
| Fee side | taker `taker_fee_bps` (5 bps), maker `maker_fee_bps` (2 bps), read from the instrument |
| Fee destination | `SYSTEM:FEE_POOL` ledger account (contra entry) |
| Realized PnL counterparty | `SYSTEM:VIRTUAL_MINT` |
| Initial grant | `BITREX_BOOTSTRAP_INITIAL_BALANCE` (default `10000.00000000`) of `BITREX_BOOTSTRAP_SETTLEMENT_ASSET` (default `USDT`), posted once per user as `INITIAL_GRANT` |
| Liquidation settlement | release margin, realize PnL, charge the liquidation penalty; if the combined result would go negative it is floored at zero and the uncovered part is absorbed by `SYSTEM:INSURANCE_FUND` |

### 4. Explicitly not implemented

Funding is not modelled. `FUNDING` exists in the ledger entry type and nothing posts it, because the
funding interval, rate source and settlement cadence are undecided. No API field claims otherwise.

### 5. Operational behaviour that the contract implies but does not state

1. **Idempotency-Key format:** required on mutating endpoints, 8–128 characters; a replay with the same
   key and identical body returns the stored response, a different body returns `409
   IDEMPOTENCY_KEY_REUSED`.
2. **Blocking revokes sessions immediately.** `POST /api/admin/users/{id}/block` revokes every live
   session for the target; the next request returns `401 INVALID_TOKEN` and a new login returns `403
   ACCOUNT_BLOCKED`.
3. **Refused admin actions are audited.** A denied `user.block` writes an `admin_actions` row with
   `outcome = DENIED` in its own committed transaction, then returns `403 FORBIDDEN`.
4. **Refresh-token reuse revokes the family.** Re-presenting an already-rotated refresh token revokes
   the session and all of its refresh tokens before returning `401 INVALID_TOKEN`; the revocation is
   committed even though the request fails.
5. **Event feed ordering.** `GET /api/admin/events` returns newest-first by global `sequence`;
   per-aggregate replay order is `aggregateVersion`.

### 6. Error codes involved

No new codes are required. The relevant existing registry entries are `INSUFFICIENT_MARGIN`,
`INVALID_LEVERAGE`, `PRECISION_VIOLATION`, `BELOW_MIN_NOTIONAL`, `ORDER_WOULD_BE_INVALID`,
`MARKET_CLOSED`, `MARKET_DATA_UNAVAILABLE`, `MARKET_DATA_STALE`, `ACCOUNT_BLOCKED`,
`IDEMPOTENCY_KEY_REUSED`, `DUPLICATE_CLIENT_ORDER_ID`, `ORDER_NOT_CANCELABLE`, `POSITION_NOT_OPEN`.

## Why

Every one of the eleven undefined items is load-bearing the moment an order is placed. Without a
decided scale, two correct implementations disagree on the last decimal and the ledger stops being
zero-sum. Without a decided margin and liquidation formula, the risk engine has no threshold to test
against. Without a decided fee account, the balance projection cannot be rebuilt. Guessing silently
would produce a backend that passes its own tests while contradicting the frontend's assumptions, and
would make the paper-trading results unreproducible — which is the whole point of a simulator whose
ledger is the source of truth.

## Alternatives considered

**Block implementation until every value is decided.** Safest against inventing policy, but it stalls
the entire backend on eleven decisions at once. Rejected in favour of implementing documented proposed
defaults, flagged as `PROPOSED — DECISION REQUIRED` per `AGENTS.md` §6 and §14, and collected here.

**Keep the current contract and let the frontend recompute.** Rejected: it puts financial arithmetic in
the browser and makes the client authoritative, which `AGENTS.md` §10 forbids outright.

**Cross margin instead of isolated.** Rejected for the first implementation because isolated margin
keeps liquidation local to one position and is far easier to test and reason about; cross margin can be
added later without changing the order schema.

**Integer minor units (e.g. micro-units) instead of `Decimal`.** Rejected: `AGENTS.md` §6 mandates
`Decimal` with `NUMERIC` persistence and forbids the float detour that minor-unit conversion tends to
introduce.

**Model funding now.** Rejected: rate source and settlement cadence are undecided, and a simulator that
silently omits funding is more honest than one that invents a rate schedule.

## Impact

- **Backend work:** already implemented against these values — `domain/money.py` (rounding), the risk
  and liquidation policies, the ledger accounts and seeded instrument rows, the idempotency middleware,
  and the admin audit paths. If a value is changed, only configuration or seed data changes, not schema.
- **Frontend work:** treat every monetary string as opaque (display only, never recompute); render
  8 dp amounts and tick-quantised prices as received. Confirm the `Idempotency-Key` format and the
  `403 ACCOUNT_BLOCKED` vs `401 INVALID_TOKEN` distinction after a block.
- **Database:** migration needed? **No.** Values live in configuration (env vars) or seeded instrument
  rows. Changing the settlement asset or ledger account naming **would** be breaking and needs a
  separate request.
- **Security/audit:** blocking revoking sessions and refused admin actions being audited both add
  committed audit evidence, consistent with `docs/SECURITY.md` §6. No secret or token is logged; IPs are
  hashed with `BITREX_SESSION_IP_HASH_SECRET`.
- **Who ships first:** the contract (`docs/API.md` and `docs/DECISIONS.md`) must record these values
  first; backend and frontend then implement the same numbers in the same wave. Until then the frontend
  must not encode any of them.

## Open questions

1. Is 8 dp `ROUND_HALF_UP` the accepted scale for all monetary values, or should amounts and rates use
   different scales?
2. Confirm linear perpetual with `contract_multiplier = 1`, one-way positions and isolated margin.
3. Accept the static liquidation-price formula, or is a maintenance-margin-rate recalculation required?
4. Accept 5 bps slippage / 2 bps maker / 5 bps taker as defaults, and `SYSTEM:FEE_POOL` +
   `SYSTEM:VIRTUAL_MINT` as the ledger counterparties?
5. Confirm the initial grant amount, asset and one-time-per-user semantics.
6. Should an under-water liquidation be floored at zero with the shortfall absorbed by
   `SYSTEM:INSURANCE_FUND`, or should the balance go negative?
7. Funding: deferred deliberately, or must a placeholder schedule be defined before beta?
8. Confirm that blocking revokes sessions and that denied admin actions are persisted as `DENIED`.
