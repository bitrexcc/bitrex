# Change request: candle, depth, and 24h market statistics endpoints

**Requester:** Person B (frontend)
**Date:** 2026-10-30
**Status:** Open — awaiting a maintainer decision and a coordinated `docs/API.md` update

## Affected contract

`docs/API.md` §7.2 (Market data schemas) and §8 (Endpoint index, `/api/market`). No section currently
defines candles, order-book depth, or 24-hour statistics.

## Why

The trading terminal and markets screen require a price chart, an order book, and 24h change /
high / low / volume. The contract exposes only `MarketPrice` (`lastPrice`, `markPrice`, `priceSource`,
`updatedAt`, `isStale`) and `Instrument` precision metadata.

Today the frontend does **not** invent these endpoints. In `NEXT_PUBLIC_DATA_MODE=mock` it renders
explicitly labelled demo candles/depth/statistics from the local mock adapter; in `api` mode it shows
an explanatory "not in the contract" state. That is honest but incomplete for production.

## Proposed additions (shapes only — semantics need a decision)

### `GET /api/market/candles`

Query: `instrumentId` (required), `interval` (e.g. `1m`,`5m`,`15m`,`1h`,`4h`,`1d`), `limit`
(1–500, default 200), optional `from`/`to`.

Response `200`: `{ "data": Candle[], "pagination": … }`

```ts
interface Candle {
  instrumentId: string;
  symbol: string;
  interval: string;
  openTime: string;   // RFC 3339 UTC
  closeTime: string;
  open: string; high: string; low: string; close: string; // decimal strings
  volume: string;
  isClosed: boolean;
  source: "MARK" | "LAST" | "NONE";
}
```

Errors: `400 VALIDATION_ERROR`, `401`, `503 MARKET_DATA_UNAVAILABLE`, `503 MARKET_DATA_STALE`.

### `GET /api/market/depth`

Query: `instrumentId` (required), `limit` (1–50, default 20).

Response `200`: `OrderBookSnapshot` — `{ instrumentId, symbol, bids: Level[], asks: Level[],
updatedAt, isStale }`, `Level = { price: string; quantity: string }`.

Errors: as candles. Depth is provider-dependent; whether aggregated depth is simulated or proxied
must be stated, because a paper-trading simulator may not have real depth.

### 24h statistics

Either extend `MarketPrice` with `change24hPercent`, `high24h`, `low24h`, `volume24h` (all decimal
strings, nullable when the provider lacks them), or add `GET /api/market/stats?instrumentIds=…`.
Extending `MarketPrice` avoids a second request per symbol.

## Additional gaps found while building

1. **Daily realized PnL** — `Balance.realizedPnlTotal` is all-time; the dashboard cannot show
   "today's realized PnL" without a windowed aggregate (`GET /api/account/balance?window=today` or a
   field on the balance snapshot). Currently labelled "all-time".
2. **Registered-user count / platform totals** — admin overview needs a total user count and
   cross-user order counts not present in `TradeStats`. A `GET /api/admin/summary` (users, orders,
   positions, windowed volume) would avoid summing pages client-side, which is forbidden.
3. **Session/profile mutations** — no endpoint to change display name, email, or password; the
   profile screen is read-only by design.
4. **Cancellation confirmation code** — `DELETE /api/orders/{id}` leaves the already-cancelled result
   as **PROPOSED** (`200` vs `409`). The UI handles both, but the choice must be documented.
5. **Blocked-account read access** — the UI currently treats `ACCOUNT_BLOCKED` during refresh as a
   terminal state showing history-free messaging; whether blocked users retain read access to their
   own history is still **PROPOSED**.

## Compatibility impact

All additions are additive on a new contract version; no existing field changes. Decimal strings and
the existing envelopes are preserved. The frontend already isolates these calls behind
`lib/api/contract.ts`, so implementation is an adapter change, not a page rewrite.

## Ship order

Backend defines and implements the endpoints first (and records the market-data source decision in
`docs/DECISIONS.md`). The frontend then replaces the demo extras with real calls; no mock fallback
will be introduced in `api` mode.
