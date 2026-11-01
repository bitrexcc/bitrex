# Change request: financial policies and numeric defaults

- **Status:** PROPOSED — DECISION REQUIRED
- **Owner:** backend agent (Person A)
- **Date:** 2026-10-31
- **Affected contract sections:** `docs/API.md` §7.2–§7.5 (money representation, balance, order,
  position, fill schemas), §11 (account/ledger), §12 (orders/positions), §14 (admin stats);
  `docs/DATABASE.md` (numeric scales, ledger accounts); `docs/DECISIONS.md` (ADR-0007, 0008, 0009,
  0010, 0011, 0014, 0015, 0018, 0020, 0022).

`docs/API.md` fixes shapes, statuses and error codes but deliberately leaves several numeric and
modelling choices open. The backend cannot execute without picking values, so the implementation uses
the defaults below. They are **proposed**, applied consistently on both sides of the API boundary, and
must be confirmed or replaced by the maintainers before this is treated as an agreed contract.

## 1. Money representation and rounding

| Rule | Proposed value | Where |
| --- | --- | --- |
| Scale for amounts, fees, PnL, margin | 8 decimal places, `ROUND_HALF_UP` | `domain/money.py` |
| Scale for rates | 8 decimal places, `ROUND_HALF_UP` | `domain/money.py` |
| Price grid | instrument `price_tick_size`, nearest, half up | `domain/money.py` |
| Quantity grid | instrument `quantity_step_size`, **rounded down** | `domain/money.py` |
| Wire format | fixed-scale decimal **strings**; floats are rejected at parse time | presentation schemas |

Consequence for the frontend: prices arrive quantised to the instrument tick (e.g. `"65032.50"`), not to
8 dp. Quantities are never rounded up, so a client never receives more exposure than it asked for.

## 2. Contract model

| Rule | Proposed value |
| --- | --- |
| Contract type | Linear perpetual, `contract_multiplier = 1` |
| Position model | One-way: at most one open position per user + instrument |
| Margin | Isolated, per position |
| Initial margin | `notional / leverage`, quantised to 8 dp |
| Maintenance margin | `notional × maintenance_margin_rate` (instrument, seeded `0.005`) |
| Liquidation | `equity(position) ≤ maintenance_margin`; static liquidation price `entry × (1 ∓ 1/leverage ± mmr)` |
| Leverage bounds | `1 … instrument.max_leverage` (seeded 20); free plan grants all implemented features (ADR-0018) |

## 3. Execution, fees and settlement

| Rule | Proposed value |
| --- | --- |
| Market fill price | last price ± `slippage_bps` (default 5 bps), quantised to tick |
| Limit fill | a resting order fills when the market crosses its limit price |
| Fee side | taker `taker_fee_bps` (5 bps), maker `maker_fee_bps` (2 bps), read from the instrument |
| Fee destination | `SYSTEM:FEE_POOL` ledger account (contra entry) |
| Realized PnL counterparty | `SYSTEM:VIRTUAL_MINT` |
| Initial grant | `BITREX_BOOTSTRAP_INITIAL_BALANCE` (default `10000.00000000`) of `BITREX_BOOTSTRAP_SETTLEMENT_ASSET` (default `USDT`), posted once per user as `INITIAL_GRANT` |
| Liquidation settlement | release margin, realize PnL, charge the liquidation penalty; if the combined result would go negative it is floored at zero and the uncovered part is absorbed by `SYSTEM:INSURANCE_FUND` |

## 4. Explicitly not implemented

Funding is not modelled. `FUNDING` exists in the ledger entry type and nothing posts it, because the
funding interval, rate source and settlement cadence are undecided. No API field claims otherwise.

## 5. Operational behaviour that the contract implies but does not state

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
   per-aggregate replay order is `aggregateVersion`. Replay is deterministic only for aggregates whose
   payloads are complete and whose external inputs (prices, clock) were recorded — the event log alone
   is not a proof of determinism.

## 6. Error codes involved

No new codes are required. The relevant existing registry entries are `INSUFFICIENT_MARGIN`,
`INVALID_LEVERAGE`, `PRECISION_VIOLATION`, `BELOW_MIN_NOTIONAL`, `ORDER_WOULD_BE_INVALID`,
`MARKET_CLOSED`, `MARKET_DATA_UNAVAILABLE`, `MARKET_DATA_STALE`, `ACCOUNT_BLOCKED`,
`IDEMPOTENCY_KEY_REUSED`, `DUPLICATE_CLIENT_ORDER_ID`, `ORDER_NOT_CANCELABLE`, `POSITION_NOT_OPEN`.

## 7. Migration / compatibility impact

No schema change is requested. The values above live in configuration (env vars) or in seeded
instrument rows, so tuning them changes behaviour without a migration. Changing settlement asset or
ledger account naming **would** be a breaking contract change and needs a separate request.

## 8. Ship order

The contract (`docs/API.md` / `docs/DECISIONS.md`) must record these values first; backend and frontend
then implement the same numbers. Until then the frontend must treat every monetary string as opaque
(display, never recompute), which it already does.
