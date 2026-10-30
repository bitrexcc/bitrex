import type {
  Account,
  AdminAction,
  AdminUserSummary,
  Balance,
  DemoCandle,
  DemoMarketStats,
  DemoOrderBook,
  Entitlement,
  ErrorRecord,
  EventRecord,
  FeatureFlag,
  Fill,
  Instrument,
  LedgerEntry,
  MarketPrice,
  MarketStatus,
  Order,
  Plan,
  Position,
  Subscription,
  SystemStatus,
  TradeStats,
  User,
} from "@/types/contract";

/**
 * Deterministic demo fixtures for `NEXT_PUBLIC_DATA_MODE=mock`.
 *
 * Everything here is fictional and clearly labelled in the UI (persistent DEMO banner). The values
 * are hand-written or generated with a seeded PRNG; no exchange is contacted. This module is only
 * reachable through the explicit mock adapter and is refused in production unless both
 * `NEXT_PUBLIC_DATA_MODE=mock` and `NEXT_PUBLIC_ALLOW_MOCK=true` are set.
 */

/** Frozen anchor so the demo is deterministic across reloads. */
export const ANCHOR = Date.UTC(2026, 9, 30, 12, 0, 0);

export function iso(offsetMs: number): string {
  return new Date(ANCHOR + offsetMs).toISOString().replace(/\.(\d{3})Z$/, ".$1Z");
}

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

function seeded(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4_294_967_296;
  };
}

export const DEMO_CREDENTIALS = {
  trader: { email: "trader@bitrex.test", password: "DemoPassword123!" },
  admin: { email: "admin@bitrex.test", password: "AdminPassword123!" },
} as const;

export const DEMO_TRADER: User = {
  id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
  email: DEMO_CREDENTIALS.trader.email,
  displayName: "Demo Trader",
  status: "ACTIVE",
  roles: ["USER"],
  createdAt: iso(-30 * DAY),
  lastActiveAt: iso(-5 * MINUTE),
};

export const DEMO_ADMIN: User = {
  id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
  email: DEMO_CREDENTIALS.admin.email,
  displayName: "Demo Operator",
  status: "ACTIVE",
  roles: ["USER", "ADMIN"],
  createdAt: iso(-45 * DAY),
  lastActiveAt: iso(-2 * MINUTE),
};

export const DEMO_ACCOUNT: Account = {
  id: "cccccccc-cccc-4ccc-8ccc-cccccccccccc",
  userId: DEMO_TRADER.id,
  status: "ACTIVE",
  settlementAsset: "USDT",
  createdAt: iso(-30 * DAY),
};

export const DEMO_BALANCE: Balance = {
  settlementAsset: "USDT",
  collateralBalance: "98400.00",
  reservedMargin: "1596.00",
  unrealizedPnl: "229.748",
  equity: "100225.748",
  freeMargin: "90270.00",
  realizedPnlTotal: "139.70",
  asOf: iso(-3_000),
  priceSource: "MARK",
};

export const INSTRUMENTS: Instrument[] = [
  {
    id: "11111111-1111-4111-8111-111111111111",
    symbol: "BTCUSDT",
    baseAsset: "BTC",
    quoteAsset: "USDT",
    contractType: "PERPETUAL",
    status: "ACTIVE",
    priceTickSize: "0.10",
    quantityStepSize: "0.001",
    minQuantity: "0.001",
    minNotional: "5.00",
    maxLeverage: 100,
    contractMultiplier: "1",
    marginModeSupport: ["ISOLATED"],
    launchAt: null,
  },
  {
    id: "22222222-2222-4222-8222-222222222222",
    symbol: "ETHUSDT",
    baseAsset: "ETH",
    quoteAsset: "USDT",
    contractType: "PERPETUAL",
    status: "ACTIVE",
    priceTickSize: "0.01",
    quantityStepSize: "0.01",
    minQuantity: "0.01",
    minNotional: "5.00",
    maxLeverage: 75,
    contractMultiplier: "1",
    marginModeSupport: ["ISOLATED"],
    launchAt: null,
  },
  {
    id: "33333333-3333-4333-8333-333333333333",
    symbol: "SOLUSDT",
    baseAsset: "SOL",
    quoteAsset: "USDT",
    contractType: "PERPETUAL",
    status: "ACTIVE",
    priceTickSize: "0.001",
    quantityStepSize: "0.1",
    minQuantity: "0.1",
    minNotional: "5.00",
    maxLeverage: 50,
    contractMultiplier: "1",
    marginModeSupport: ["ISOLATED"],
    launchAt: null,
  },
  {
    id: "44444444-4444-4444-8444-444444444444",
    symbol: "XRPUSDT",
    baseAsset: "XRP",
    quoteAsset: "USDT",
    contractType: "PERPETUAL",
    status: "ACTIVE",
    priceTickSize: "0.0001",
    quantityStepSize: "1",
    minQuantity: "1",
    minNotional: "5.00",
    maxLeverage: 50,
    contractMultiplier: "1",
    marginModeSupport: ["ISOLATED"],
    launchAt: null,
  },
  {
    id: "55555555-5555-4555-8555-555555555555",
    symbol: "BNBUSDT",
    baseAsset: "BNB",
    quoteAsset: "USDT",
    contractType: "PERPETUAL",
    status: "ACTIVE",
    priceTickSize: "0.01",
    quantityStepSize: "0.01",
    minQuantity: "0.01",
    minNotional: "5.00",
    maxLeverage: 50,
    contractMultiplier: "1",
    marginModeSupport: ["ISOLATED"],
    launchAt: null,
  },
  {
    id: "66666666-6666-4666-8666-666666666666",
    symbol: "DOGEUSDT",
    baseAsset: "DOGE",
    quoteAsset: "USDT",
    contractType: "PERPETUAL",
    status: "ACTIVE",
    priceTickSize: "0.00001",
    quantityStepSize: "1",
    minQuantity: "1",
    minNotional: "5.00",
    maxLeverage: 25,
    contractMultiplier: "1",
    marginModeSupport: ["ISOLATED"],
    launchAt: null,
  },
];

export const BASE_PRICES: Record<string, string> = {
  BTCUSDT: "67250.40",
  ETHUSDT: "3280.15",
  SOLUSDT: "151.42",
  XRPUSDT: "0.5821",
  BNBUSDT: "592.30",
  DOGEUSDT: "0.1245",
};

export const MARKET_STATS: Record<string, DemoMarketStats> = {
  BTCUSDT: {
    change24hPercent: "2.41",
    high24h: "68110.00",
    low24h: "65120.50",
    volume24h: "1849200000.00",
  },
  ETHUSDT: {
    change24hPercent: "-1.12",
    high24h: "3348.40",
    low24h: "3244.10",
    volume24h: "742300000.00",
  },
  SOLUSDT: {
    change24hPercent: "5.83",
    high24h: "154.90",
    low24h: "141.20",
    volume24h: "213400000.00",
  },
  XRPUSDT: {
    change24hPercent: "-0.44",
    high24h: "0.5910",
    low24h: "0.5742",
    volume24h: "96400000.00",
  },
  BNBUSDT: {
    change24hPercent: "0.91",
    high24h: "598.80",
    low24h: "583.10",
    volume24h: "48200000.00",
  },
  DOGEUSDT: {
    change24hPercent: "3.27",
    high24h: "0.1288",
    low24h: "0.1189",
    volume24h: "31500000.00",
  },
};

export function marketPrices(): MarketPrice[] {
  return INSTRUMENTS.map((instrument) => ({
    instrumentId: instrument.id,
    symbol: instrument.symbol,
    lastPrice: BASE_PRICES[instrument.symbol] ?? "0",
    markPrice: BASE_PRICES[instrument.symbol] ?? "0",
    priceSource: "MARK",
    updatedAt: iso(-4_000),
    isStale: false,
  }));
}

export const DEMO_MARKET_STATUS: MarketStatus = {
  status: "OPERATIONAL",
  provider: "bitrex-demo-feed",
  lastUpdateAt: iso(-4_000),
  tradingEnabled: true,
};

export const DEMO_ORDERS: Order[] = [
  {
    id: "d1111111-1111-4111-8111-111111111111",
    clientOrderId: "demo-ord-0001",
    instrumentId: INSTRUMENTS[0]!.id,
    symbol: "BTCUSDT",
    type: "LIMIT",
    side: "BUY",
    positionSide: "LONG",
    status: "OPEN",
    price: "66000.00",
    triggerPrice: null,
    triggerBy: null,
    quantity: "0.050",
    filledQuantity: "0.000",
    averageFillPrice: null,
    reduceOnly: false,
    timeInForce: "GTC",
    leverage: 5,
    marginMode: "ISOLATED",
    takeProfit: null,
    stopLoss: {
      triggerPrice: "64000.00",
      triggerBy: "MARK_PRICE",
      price: null,
      quantity: null,
      isActive: true,
      resultingOrderId: null,
    },
    rejectionReason: null,
    createdAt: iso(-2 * HOUR),
    updatedAt: iso(-2 * HOUR),
    canceledAt: null,
    filledAt: null,
    version: 1,
  },
  {
    id: "d2222222-2222-4222-8222-222222222222",
    clientOrderId: "demo-ord-0002",
    instrumentId: INSTRUMENTS[1]!.id,
    symbol: "ETHUSDT",
    type: "LIMIT",
    side: "BUY",
    positionSide: "LONG",
    status: "PARTIALLY_FILLED",
    price: "3200.00",
    triggerPrice: null,
    triggerBy: null,
    quantity: "1.50",
    filledQuantity: "0.50",
    averageFillPrice: "3200.00",
    reduceOnly: false,
    timeInForce: "GTC",
    leverage: 3,
    marginMode: "ISOLATED",
    takeProfit: null,
    stopLoss: null,
    rejectionReason: null,
    createdAt: iso(-5 * HOUR),
    updatedAt: iso(-4 * HOUR),
    canceledAt: null,
    filledAt: null,
    version: 3,
  },
  {
    id: "d3333333-3333-4333-8333-333333333333",
    clientOrderId: "demo-ord-0003",
    instrumentId: INSTRUMENTS[0]!.id,
    symbol: "BTCUSDT",
    type: "STOP_MARKET",
    side: "SELL",
    positionSide: "LONG",
    status: "PENDING_TRIGGER",
    price: null,
    triggerPrice: "64000.00",
    triggerBy: "MARK_PRICE",
    quantity: "0.120",
    filledQuantity: "0.000",
    averageFillPrice: null,
    reduceOnly: true,
    timeInForce: "GTC",
    leverage: null,
    marginMode: null,
    takeProfit: null,
    stopLoss: null,
    rejectionReason: null,
    createdAt: iso(-3 * HOUR),
    updatedAt: iso(-3 * HOUR),
    canceledAt: null,
    filledAt: null,
    version: 1,
  },
  {
    id: "d4444444-4444-4444-8444-444444444444",
    clientOrderId: "demo-ord-0004",
    instrumentId: INSTRUMENTS[2]!.id,
    symbol: "SOLUSDT",
    type: "MARKET",
    side: "BUY",
    positionSide: "LONG",
    status: "FILLED",
    price: null,
    triggerPrice: null,
    triggerBy: null,
    quantity: "10.0",
    filledQuantity: "10.0",
    averageFillPrice: "148.20",
    reduceOnly: false,
    timeInForce: "IOC",
    leverage: 2,
    marginMode: "ISOLATED",
    takeProfit: null,
    stopLoss: null,
    rejectionReason: null,
    createdAt: iso(-26 * HOUR),
    updatedAt: iso(-26 * HOUR),
    canceledAt: null,
    filledAt: iso(-26 * HOUR),
    version: 2,
  },
  {
    id: "d5555555-5555-4555-8555-555555555555",
    clientOrderId: "demo-ord-0005",
    instrumentId: INSTRUMENTS[3]!.id,
    symbol: "XRPUSDT",
    type: "LIMIT",
    side: "SELL",
    positionSide: "SHORT",
    status: "CANCELED",
    price: "0.6500",
    triggerPrice: null,
    triggerBy: null,
    quantity: "500",
    filledQuantity: "0",
    averageFillPrice: null,
    reduceOnly: false,
    timeInForce: "GTC",
    leverage: 2,
    marginMode: "ISOLATED",
    takeProfit: null,
    stopLoss: null,
    rejectionReason: null,
    createdAt: iso(-40 * HOUR),
    updatedAt: iso(-39 * HOUR),
    canceledAt: iso(-39 * HOUR),
    filledAt: null,
    version: 2,
  },
];

export const DEMO_POSITIONS: Position[] = [
  {
    id: "e1111111-1111-4111-8111-111111111111",
    instrumentId: INSTRUMENTS[0]!.id,
    symbol: "BTCUSDT",
    side: "LONG",
    status: "OPEN",
    quantity: "0.120",
    entryPrice: "66500.00",
    markPrice: "67250.40",
    notional: "8069.05",
    leverage: 5,
    marginMode: "ISOLATED",
    isolatedMargin: "1613.81",
    liquidationPrice: "60100.00",
    unrealizedPnl: "90.048",
    realizedPnl: "0.00",
    maintenanceMargin: "40.35",
    openedAt: iso(-2 * DAY),
    updatedAt: iso(-3_000),
    closedAt: null,
    version: 4,
  },
  {
    id: "e2222222-2222-4222-8222-222222222222",
    instrumentId: INSTRUMENTS[1]!.id,
    symbol: "ETHUSDT",
    side: "SHORT",
    status: "OPEN",
    quantity: "2.00",
    entryPrice: "3350.00",
    markPrice: "3280.15",
    notional: "6560.30",
    leverage: 3,
    marginMode: "ISOLATED",
    isolatedMargin: "2186.77",
    liquidationPrice: "4310.00",
    unrealizedPnl: "139.700",
    realizedPnl: "0.00",
    maintenanceMargin: "32.80",
    openedAt: iso(-3 * DAY),
    updatedAt: iso(-3_000),
    closedAt: null,
    version: 2,
  },
];

export const DEMO_FILLS: Fill[] = [
  {
    id: "f1111111-1111-4111-8111-111111111111",
    orderId: "d4444444-4444-4444-8444-444444444444",
    positionId: null,
    instrumentId: INSTRUMENTS[2]!.id,
    symbol: "SOLUSDT",
    side: "BUY",
    price: "148.20",
    quantity: "10.0",
    notional: "1482.00",
    fee: "0.74",
    feeAsset: "USDT",
    feeRate: "0.0005",
    liquidityRole: "TAKER",
    realizedPnl: null,
    executedAt: iso(-26 * HOUR),
  },
  {
    id: "f2222222-2222-4222-8222-222222222222",
    orderId: "d2222222-2222-4222-8222-222222222222",
    positionId: null,
    instrumentId: INSTRUMENTS[1]!.id,
    symbol: "ETHUSDT",
    side: "BUY",
    price: "3200.00",
    quantity: "0.50",
    notional: "1600.00",
    fee: "0.80",
    feeAsset: "USDT",
    feeRate: "0.0005",
    liquidityRole: "MAKER",
    realizedPnl: null,
    executedAt: iso(-4 * HOUR),
  },
  {
    id: "f3333333-3333-4333-8333-333333333333",
    orderId: "d2222222-2222-4222-8222-222222222222",
    positionId: "e2222222-2222-4222-8222-222222222222",
    instrumentId: INSTRUMENTS[1]!.id,
    symbol: "ETHUSDT",
    side: "SELL",
    price: "3350.00",
    quantity: "2.00",
    notional: "6700.00",
    fee: "3.35",
    feeAsset: "USDT",
    feeRate: "0.0005",
    liquidityRole: "TAKER",
    realizedPnl: "139.70",
    executedAt: iso(-3 * DAY),
  },
  {
    id: "f4444444-4444-4444-8444-444444444444",
    orderId: "d1111111-1111-4111-8111-111111111111",
    positionId: "e1111111-1111-4111-8111-111111111111",
    instrumentId: INSTRUMENTS[0]!.id,
    symbol: "BTCUSDT",
    side: "BUY",
    price: "66500.00",
    quantity: "0.120",
    notional: "7980.00",
    fee: "3.99",
    feeAsset: "USDT",
    feeRate: "0.0005",
    liquidityRole: "TAKER",
    realizedPnl: null,
    executedAt: iso(-2 * DAY),
  },
  {
    id: "f5555555-5555-4555-8555-555555555555",
    orderId: "d5555555-5555-4555-8555-555555555555",
    positionId: null,
    instrumentId: INSTRUMENTS[3]!.id,
    symbol: "XRPUSDT",
    side: "SELL",
    price: "0.6500",
    quantity: "500",
    notional: "325.00",
    fee: "0.16",
    feeAsset: "USDT",
    feeRate: "0.0005",
    liquidityRole: "MAKER",
    realizedPnl: "0.00",
    executedAt: iso(-41 * HOUR),
  },
];

export const DEMO_LEDGER: LedgerEntry[] = [
  {
    id: "1a000001-0000-4000-8000-000000000001",
    transactionId: "2b000001-0000-4000-8000-000000000001",
    accountType: "COLLATERAL",
    entryType: "INITIAL_GRANT",
    amount: "100000.00",
    asset: "USDT",
    referenceType: null,
    referenceId: null,
    description: "Initial virtual grant",
    postedAt: iso(-30 * DAY),
  },
  {
    id: "1a000002-0000-4000-8000-000000000002",
    transactionId: "2b000002-0000-4000-8000-000000000002",
    accountType: "RESERVED_MARGIN",
    entryType: "MARGIN_RESERVE",
    amount: "-1613.81",
    asset: "USDT",
    referenceType: "POSITION",
    referenceId: "e1111111-1111-4111-8111-111111111111",
    description: "Isolated margin reserved for BTCUSDT long",
    postedAt: iso(-2 * DAY),
  },
  {
    id: "1a000003-0000-4000-8000-000000000003",
    transactionId: "2b000003-0000-4000-8000-000000000003",
    accountType: "COLLATERAL",
    entryType: "FEE",
    amount: "-3.99",
    asset: "USDT",
    referenceType: "TRADE",
    referenceId: "f4444444-4444-4444-8444-444444444444",
    description: "Taker fee",
    postedAt: iso(-2 * DAY),
  },
  {
    id: "1a000004-0000-4000-8000-000000000004",
    transactionId: "2b000004-0000-4000-8000-000000000004",
    accountType: "REALIZED_PNL",
    entryType: "REALIZED_PNL",
    amount: "139.70",
    asset: "USDT",
    referenceType: "POSITION",
    referenceId: "e2222222-2222-4222-8222-222222222222",
    description: "Realized PnL on ETHUSDT short",
    postedAt: iso(-3 * DAY),
  },
  {
    id: "1a000005-0000-4000-8000-000000000005",
    transactionId: "2b000005-0000-4000-8000-000000000005",
    accountType: "COLLATERAL",
    entryType: "FUNDING",
    amount: "-1.24",
    asset: "USDT",
    referenceType: "FUNDING_ROUND",
    referenceId: null,
    description: "Funding settlement (demo)",
    postedAt: iso(-8 * HOUR),
  },
];

export const DEMO_PLAN: Plan = {
  id: "99999999-9999-4999-8999-999999999999",
  code: "FREE",
  name: "Free paper trading",
  description:
    "Every feature implemented today is available on the free plan. Billing does not exist in this contract.",
  features: [
    { featureKey: "orders.advanced_types" },
    { featureKey: "positions.full_close" },
    { featureKey: "trading.stop_orders" },
  ],
  isDefault: true,
};

export const DEMO_SUBSCRIPTION: Subscription = {
  plan: DEMO_PLAN,
  status: "ACTIVE",
  startedAt: iso(-30 * DAY),
  currentPeriodEnd: null,
};

export const DEMO_ENTITLEMENTS: Entitlement[] = [
  {
    featureKey: "orders.advanced_types",
    allowed: true,
    source: "PLAN",
    reason: "Free plan grants every implemented feature (ADR-0018).",
  },
  {
    featureKey: "positions.full_close",
    allowed: true,
    source: "PLAN",
    reason: "Free plan grants every implemented feature (ADR-0018).",
  },
  {
    featureKey: "trading.stop_orders",
    allowed: true,
    source: "FLAG",
    reason: "Feature flag trading.stop_orders is enabled by default.",
  },
];

const EVENT_TYPES = [
  "user.registered.v1",
  "order.accepted.v1",
  "order.filled.v1",
  "position.opened.v1",
  "position.closed.v1",
  "ledger.transaction.posted.v1",
  "feature_flag.updated.v1",
  "admin.user.blocked.v1",
] as const;

export function demoTimelineEvents(count: number): EventRecord[] {
  const random = seeded(20261030);
  const events: EventRecord[] = [];
  for (let index = 0; index < count; index += 1) {
    const eventType = EVENT_TYPES[Math.floor(random() * EVENT_TYPES.length)] ?? "order.accepted.v1";
    const aggregateType = eventType.startsWith("order")
      ? "ORDER"
      : eventType.startsWith("position")
        ? "POSITION"
        : eventType.startsWith("ledger")
          ? "LEDGER_TRANSACTION"
          : "USER";
    events.push({
      eventId: `ea${String(index).padStart(6, "0")}-0000-4000-8000-000000000000`,
      eventType,
      schemaVersion: 1,
      aggregateType,
      aggregateId:
        aggregateType === "ORDER"
          ? "d1111111-1111-4111-8111-111111111111"
          : aggregateType === "POSITION"
            ? "e1111111-1111-4111-8111-111111111111"
            : DEMO_TRADER.id,
      aggregateVersion: index + 1,
      sequence: 1000 + (count - index),
      userId: index % 5 === 0 ? DEMO_ADMIN.id : DEMO_TRADER.id,
      occurredAt: iso(-index * 17 * MINUTE - 3 * MINUTE),
      recordedAt: iso(-index * 17 * MINUTE - 3 * MINUTE + 240),
      correlationId: `corr-${String(index).padStart(4, "0")}`,
      causationId: index > 0 ? `corr-${String(index - 1).padStart(4, "0")}` : null,
      payload: {
        symbol: "BTCUSDT",
        side: index % 2 === 0 ? "BUY" : "SELL",
        quantity: "0.050",
        price: "67250.40",
        note: "Demo payload — not produced by a backend.",
      },
    });
  }
  return events;
}

const OTHER_USERS: Array<Pick<AdminUserSummary, "id" | "email" | "displayName" | "status">> = [
  {
    id: "c1c1c1c1-1111-4111-8111-111111111111",
    email: "maya@example.com",
    displayName: "Maya Chen",
    status: "ACTIVE",
  },
  {
    id: "c2c2c2c2-2222-4222-8222-222222222222",
    email: "omar@example.com",
    displayName: "Omar Haddad",
    status: "ACTIVE",
  },
  {
    id: "c3c3c3c3-3333-4333-8333-333333333333",
    email: "lena@example.com",
    displayName: "Lena Fischer",
    status: "BLOCKED",
  },
  {
    id: "c4c4c4c4-4444-4444-8444-444444444444",
    email: "ravi@example.com",
    displayName: "Ravi Patel",
    status: "ACTIVE",
  },
  {
    id: "c5c5c5c5-5555-4555-8555-555555555555",
    email: "sofia@example.com",
    displayName: "Sofia Rossi",
    status: "SUSPENDED",
  },
  {
    id: "c6c6c6c6-6666-4666-8666-666666666666",
    email: "kenji@example.com",
    displayName: "Kenji Sato",
    status: "ACTIVE",
  },
];

function adminSummary(user: User, overrides: Partial<AdminUserSummary> = {}): AdminUserSummary {
  return {
    ...user,
    balance: {
      ...DEMO_BALANCE,
      collateralBalance: "25000.00",
      reservedMargin: "0.00",
      unrealizedPnl: "0.00",
      equity: "25000.00",
      freeMargin: "25000.00",
      realizedPnlTotal: "0.00",
    },
    openPositionCount: 0,
    openOrderCount: 0,
    lastActivityAt: user.lastActiveAt,
    blockedAt: null,
    blockedReason: null,
    ...overrides,
  };
}

export function demoAdminUsers(): AdminUserSummary[] {
  return [
    adminSummary(DEMO_TRADER, {
      balance: DEMO_BALANCE,
      openPositionCount: DEMO_POSITIONS.length,
      openOrderCount: DEMO_ORDERS.filter(
        (order) => order.status === "OPEN" || order.status === "PARTIALLY_FILLED",
      ).length,
      lastActivityAt: iso(-5 * MINUTE),
    }),
    adminSummary(DEMO_ADMIN),
    ...OTHER_USERS.map((user, index) =>
      adminSummary(
        {
          ...user,
          roles: ["USER"],
          createdAt: iso(-(12 + index * 4) * DAY),
          lastActiveAt: index % 3 === 0 ? null : iso(-(index + 1) * HOUR),
        },
        {
          balance:
            index === 2
              ? null
              : {
                  ...DEMO_BALANCE,
                  collateralBalance: `${10000 + index * 2500}.00`,
                  equity: `${10000 + index * 2500}.00`,
                  freeMargin: `${10000 + index * 2500}.00`,
                  reservedMargin: "0.00",
                  unrealizedPnl: "0.00",
                  realizedPnlTotal: `${index * 50}.00`,
                },
          openPositionCount: index % 2,
          openOrderCount: index % 3,
          blockedAt: index === 2 ? iso(-6 * DAY) : null,
          blockedReason: index === 2 ? "Repeated policy violations (demo)." : null,
          lastActivityAt: index % 3 === 0 ? null : iso(-(index + 1) * HOUR),
        },
      ),
    ),
  ];
}

export const DEMO_ADMIN_ORDERS = DEMO_ORDERS.map((order, index) => ({
  ...order,
  userId: index % 2 === 0 ? DEMO_TRADER.id : OTHER_USERS[0]!.id,
  userEmail: index % 2 === 0 ? DEMO_TRADER.email : OTHER_USERS[0]!.email,
}));

export const DEMO_ADMIN_POSITIONS = DEMO_POSITIONS.map((position, index) => ({
  ...position,
  userId: index % 2 === 0 ? DEMO_TRADER.id : OTHER_USERS[0]!.id,
  userStatus: "ACTIVE" as const,
}));

export const DEMO_ADMIN_FILLS = DEMO_FILLS.map((fill, index) => ({
  ...fill,
  userId: index % 2 === 0 ? DEMO_TRADER.id : OTHER_USERS[0]!.id,
  userEmail: index % 2 === 0 ? DEMO_TRADER.email : OTHER_USERS[0]!.email,
}));

export const DEMO_TRADE_STATS: TradeStats = {
  window: { from: iso(-DAY), to: iso(0) },
  totalVolume: "3184520.50",
  totalFills: 1842,
  totalFees: "1592.26",
  activeUsers: 6,
  openPositions: 9,
  openOrderCount: 14,
};

export const DEMO_SYSTEM_STATUS: SystemStatus = {
  database: { status: "OK", latencyMs: 4 },
  marketData: {
    status: "OK",
    provider: "bitrex-demo-feed",
    lastUpdateAt: iso(-4_000),
    stalenessSeconds: 4,
  },
  tradingEnabled: true,
  appVersion: "demo-0.1.0",
  serverTime: iso(0),
  uptimeSeconds: 412_800,
};

export const DEMO_ERRORS: ErrorRecord[] = Array.from({ length: 9 }, (_, index) => {
  const severities = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] as const;
  const severity = severities[index % severities.length] ?? "INFO";
  return {
    id: `ee${String(index).padStart(6, "0")}-0000-4000-8000-000000000000`,
    severity,
    message:
      severity === "ERROR" || severity === "CRITICAL"
        ? "Upstream market data request failed; payload redacted."
        : "Request completed with a non-blocking condition.",
    errorCode: severity === "ERROR" ? "MARKET_DATA_UNAVAILABLE" : null,
    requestId: `req-${String(index).padStart(5, "0")}`,
    correlationId: `corr-${String(index).padStart(4, "0")}`,
    userId: index % 2 === 0 ? DEMO_TRADER.id : null,
    occurredAt: iso(-index * 23 * MINUTE),
    metadata: { source: "demo", redacted: true },
  };
});

export const DEMO_FEATURE_FLAGS: FeatureFlag[] = [
  {
    key: "trading.stop_orders",
    description: "Allow stop and take-profit order entry.",
    enabled: true,
    defaultEnabled: true,
    updatedAt: iso(-4 * DAY),
    updatedBy: DEMO_ADMIN.id,
  },
  {
    key: "trading.trigger_orders",
    description: "Expose conditional trigger order types.",
    enabled: true,
    defaultEnabled: false,
    updatedAt: iso(-9 * DAY),
    updatedBy: DEMO_ADMIN.id,
  },
  {
    key: "ui.candlestick_chart",
    description: "Render the candlestick chart in the trading terminal.",
    enabled: true,
    defaultEnabled: false,
    updatedAt: iso(-2 * DAY),
    updatedBy: null,
  },
  {
    key: "admin.event_explorer",
    description: "Enable the administrative event explorer.",
    enabled: true,
    defaultEnabled: true,
    updatedAt: iso(-11 * DAY),
    updatedBy: DEMO_ADMIN.id,
  },
  {
    key: "trading.partial_close",
    description: "Partial position close. No endpoint exists yet.",
    enabled: false,
    defaultEnabled: false,
    updatedAt: iso(-20 * DAY),
    updatedBy: DEMO_ADMIN.id,
  },
];

export const DEMO_ADMIN_ACTIONS: AdminAction[] = Array.from({ length: 7 }, (_, index) => ({
  id: `ab${String(index).padStart(6, "0")}-0000-4000-8000-000000000000`,
  actorUserId: DEMO_ADMIN.id,
  actorEmail: DEMO_ADMIN.email,
  action: index % 3 === 0 ? "user.block" : index % 3 === 1 ? "feature_flag.update" : "user.unblock",
  targetType: index % 3 === 1 ? "FEATURE_FLAG" : "USER",
  targetId: index % 3 === 1 ? "trading.stop_orders" : OTHER_USERS[index % OTHER_USERS.length]!.id,
  outcome: index === 4 ? "DENIED" : "SUCCESS",
  reason: "Demo audit entry — reason recorded at write time.",
  correlationId: `corr-${String(100 + index)}`,
  metadata: { demo: true },
  occurredAt: iso(-index * 5 * HOUR),
  recordedAt: iso(-index * 5 * HOUR + 120),
}));

/** Deterministic OHLCV series. Values are demo data, never presented as live market prices. */
export function demoCandles(symbol: string, timeframe: string, count = 140): DemoCandle[] {
  const base = Number(BASE_PRICES[symbol] ?? "100");
  const timeframeMinutes: Record<string, number> = {
    "1m": 1,
    "5m": 5,
    "15m": 15,
    "1h": 60,
    "4h": 240,
    "1d": 1440,
  };
  const minutes = timeframeMinutes[timeframe] ?? 15;
  const step = minutes * MINUTE;
  const random = seeded(
    symbol.split("").reduce((acc, char) => acc + char.charCodeAt(0), 0) * 1000 + minutes,
  );

  const candles: DemoCandle[] = [];
  let price = base * (0.985 + random() * 0.02);
  const start = Math.floor(ANCHOR / step) * step - count * step;

  for (let index = 0; index < count; index += 1) {
    const open = price;
    const drift = (random() - 0.48) * base * 0.0022;
    const close = Math.max(open + drift, base * 0.85);
    const high = Math.max(open, close) + random() * base * 0.0012;
    const low = Math.min(open, close) - random() * base * 0.0012;
    const volume = 40 + random() * 180;
    candles.push({
      time: new Date(start + index * step).toISOString(),
      open: open.toFixed(2),
      high: high.toFixed(2),
      low: low.toFixed(2),
      close: close.toFixed(2),
      volume: volume.toFixed(2),
    });
    price = close;
  }
  return candles;
}

export function demoOrderBook(symbol: string): DemoOrderBook {
  const base = Number(BASE_PRICES[symbol] ?? "100");
  const tick = base > 1000 ? 1 : base > 10 ? 0.05 : 0.0001;
  const random = seeded(symbol.length * 7919);
  const bids = Array.from({ length: 12 }, (_, index) => ({
    price: (base - tick * (index + 1)).toFixed(base > 100 ? 2 : 4),
    quantity: (0.2 + random() * 2.4).toFixed(3),
  }));
  const asks = Array.from({ length: 12 }, (_, index) => ({
    price: (base + tick * (index + 1)).toFixed(base > 100 ? 2 : 4),
    quantity: (0.2 + random() * 2.4).toFixed(3),
  }));
  return { bids, asks };
}
