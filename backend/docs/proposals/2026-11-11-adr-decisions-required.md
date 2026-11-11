# Proposal: resolve the ADRs that gate the trading backend

**Date:** 2026-11-11
**Author:** Person A (backend agent)
**Status:** `BLOCKED — DECISION REQUIRED` (owner: PO, except where noted)
**Shared files touched:** none. This document is a proposal only. `docs/` was not modified.

---

## 1. Why this document exists

`backend/AGENTS.md` §1 says:

> If a required behavior is `DECISION REQUIRED`, **stop and ask**. Do not pick a value and move on.

`docs/DECISIONS.md` states that the application cannot be implemented correctly until ADR-006, 007,
009, 010, 011, 012, 017, 023 and 024 are resolved. `docs/API.md` §8 repeats the gate for every
trading endpoint, and marks the whole authentication section `PROPOSED — DECISION REQUIRED`.

So the backend cannot be completed end-to-end without the answers in §3 below. What *can* be built
without guessing has been built and tested (§2). Nothing here invents a financial value.

---

## 2. What is implemented and verified today

| Area | State | Evidence |
| --- | --- | --- |
| Decimal policy (ADR-008, PROPOSED) | Implemented, isolated in one module so it is reversible | `domain/value_objects.py`, `tests/unit/test_value_objects.py` |
| Error registry (API §3.2) | Implemented 1:1 with the documented 31 codes | `domain/exceptions.py`, `tests/unit/test_error_registry.py` |
| Double-entry ledger primitives | Balanced transactions, fold-derived balances, compensating entries, immutability | `domain/ledger.py`, `tests/unit/test_ledger.py` |
| Event envelope (ADR-013, PROPOSED) | Documented catalogue only, `occurred_at` from `IClock`, no persistence fields in Domain | `domain/events.py`, `tests/unit/test_events.py` |
| Order state machine | Transcribed from `docs/DATABASE.md` §5.6 | `domain/state_machines.py`, `tests/unit/test_state_machine.py` |
| Port catalogue (ARCHITECTURE §4.2) | 11 documented ports + 3 added ports, all typed | `application/ports.py` |
| Use cases | `GetDerivedBalance`, `ResolveEntitlements`, `ListPlans`, `ListFeatureFlags`, `UpdateFeatureFlag`, `FeatureGate` | `application/use_cases/`, `tests/unit/test_use_cases.py` |
| Entitlement call discipline (ADR-018) | Call asserted per feature key, blocked-before-plan ordering asserted | `tests/unit/test_use_cases.py` |
| Flag audit (ADR-019) | State + `admin_actions` row + `feature_flag.changed` event in one unit of work | `tests/unit/test_use_cases.py` |
| Clock / UUIDv7 | Real adapters, no clock read in Domain | `infrastructure/clock.py`, `infrastructure/ids.py` |
| Structured logging + redaction (ADR-020 interim) | JSON lines with `correlationId`, secrets redacted | `infrastructure/observability.py` |
| HTTP error envelope (API §3.1) | Uniform body, `X-Correlation-Id` on every response, no internals leaked | `presentation/errors.py`, `presentation/middleware.py`, `tests/unit/test_error_handlers.py` |
| `GET /api/plans` (API §9.1) | Wired end-to-end, response asserted byte-for-byte | `presentation/routers/plans.py`, `tests/integration/test_api.py` |

Checks actually executed (see the hand-off message for the raw output):
`ruff check` ✅ · `ruff format --check` ✅ · `mypy` (strict, 35 files) ✅ ·
`scripts/check_architecture.py` ✅ · `pytest` **143 passed** ✅.

---

## 3. Decisions needed

Recommended options are quoted from `docs/DECISIONS.md`; they are **not** decisions.

| ADR | Question | Blocks | Recommendation (from the ADR) |
| --- | --- | --- | --- |
| **006** | Mark price or last price for PnL, margin ratio, liquidation? | Liquidation engine, margin ratio, `equity`/`unrealizedPnl` in `GET /api/account/balance`, `markPrice` semantics | Option 1: mark for risk, last for display/fills |
| **007** | One-way (net) or hedge positions? | `positions` uniqueness, every close path, `POST /api/orders` | One-way, keeping `position_side` |
| **009** | Fee model? | `fee.charged` payload, `trades.fee`, ledger fee postings | (a) maker/taker percentage of notional, per fill |
| **010** | Funding simulation? | `funding.applied`, `FUNDING` postings, position PnL display | (b) configured per-instrument rate on a fixed interval |
| **011** | Initial/maintenance margin policy? | `MarginRequirement`, `positions.leverage`, liquidation trigger | (c) user-selectable leverage with a per-instrument cap |
| **012** | Liquidation execution and bankruptcy? | Liquidation engine, `position.liquidated`, `LIQUIDATION` postings | (a) market-close at mark, balance clamped at zero, residual to `LIQUIDATION` |
| **014** | Market data source? | `IMarketDataProvider` production adapter, `GET /api/market/*` | (d) hybrid, (b) recorded series first |
| **017** | Authentication/session strategy? | **All** `/api/auth/*`, the `sessions` table shape, `get_current_user`, every `authenticated` route, `IAuthProvider` token methods | (a) short JWT access + opaque rotating refresh in `HttpOnly` cookie |
| **020** | Observability beyond logs? | Metrics/tracing/error-aggregator adapters | (a) structured logs now, (b) later |
| **022** | Admin role provisioning? | `POST /api/admin/users/{userId}/roles` (explicitly not implementable) | (a) operator-run seed/script |
| **023** | Contract sizing / quantity units? | `orders`/`positions`/`trades` quantity meaning, `POST /api/orders` | (a) base-asset units + per-instrument scale/min |
| **024** | Isolated or cross margin? | Reserved-margin ledger postings, `margin_mode` | (a) isolated only, column retained |

Also needed, but smaller:

- **ADR-008 sign-off** — the current implementation follows the PROPOSED table. It is reversible
  (one module) but must be signed off before financial code ships.
- **ADR-015 (transport)** — no streaming endpoint exists and none is documented; polling is assumed
  by default, and the backend exposes none today.
- **Event payload schemas** — `docs/ARCHITECTURE.md` §5.6 says each event payload is documented
  alongside its implementation. Only `feature_flag.changed` v1 is documented so far (in
  `application/use_cases/feature_flags.py`). Order/position/ledger payloads need the same treatment
  before those events are emitted.

---

## 4. What happens once these are answered

In dependency order, still inside `backend/` only:

1. **ADR-017** → `sessions` table + `IAuthProvider` token methods + `/api/auth/*` + `get_current_user`
   / `require_admin` dependencies + the `401`/`403` route matrix tests.
2. **ADR-005/017** → Alembic `env.py` and the first feature-scoped migration (identity + roles),
   then ledger/event, then trading. One migration per feature, never the whole schema at once.
3. **ADR-023/007/024/011/009** → `orders`, `positions`, `trades` models and the order use cases.
4. **ADR-006/011/012** → mark-price risk, margin ratio, liquidation, and the `equity` /
   `unrealizedPnl` fields of `GET /api/account/balance`.
5. **ADR-010** → funding scheduler and postings.
6. **ADR-014** → the market-data adapter and `GET /api/market/{prices,instruments,status}`.
7. **ADR-022** → admin role provisioning (the roles endpoint stays unimplemented until then).

---

## 5. Contract gaps found while implementing

Reported here rather than edited into shared docs (§8 of the root `AGENTS.md`).

1. **`IOrderMatchingEngine` is not declared.** Its result needs a fee model (ADR-009), contract
   sizing (ADR-023) and margin policy (ADR-011). Declaring it now would force an invented shape.
2. **Three ports are added** beyond the catalogue, each with a deterministic double and contract
   test: `IIdGenerator`, `IPlanRepository`, `IAdminActionRepository`. They are implementation
   seams, not contract elements, but the catalogue in `docs/ARCHITECTURE.md` §4.2 should list them.
3. **`GET /api/account/balance` cannot be returned in full.** `equity` and `unrealizedPnl` require
   ADR-006/011. `GetDerivedBalance` deliberately returns only ledger-derived figures and is
   **not** wired to a route, so no partial response can be mistaken for the real one.
4. **`feature_flags.default_value` cannot be validated at startup** for money-moving flags
   (`ck_feature_flags_default_safe` is documented as "no automatic constraint possible"). That
   startup check needs the documented list of money-moving flag keys; today only
   `trading.market_orders_enabled` appears in `docs/API.md` §10.11.
5. **Frontend compatibility could not be verified.** `frontend/` is scaffold-only: there is no API
   client and no generated TypeScript types, contrary to the assumption that it was implemented.
   `GET /api/plans` is asserted against `docs/API.md` §9.1 instead.

---

## 6. Approval

To proceed, reply with the twelve choices from §3 (for example "006→1, 007→1, 009→a, 010→b, 011→c,
012→a, 014→b, 017→a, 020→a, 022→a, 023→a, 024→a"). A human merges the accepted entries into
`docs/DECISIONS.md`; this agent must not edit that shared file.
