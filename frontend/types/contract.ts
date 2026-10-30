import type { IsoTimestamp, Uuid } from "@/types/api";

/**
 * Typed projection of `docs/API.md` §7 (wire schemas).
 *
 * The contract is authoritative. These interfaces exist because the backend (and therefore its
 * OpenAPI document) does not exist yet; when it does, generated types replace them (ADR-0025).
 * Enum values may be added server-side, so every render path uses label helpers with a neutral
 * fallback rather than assuming a closed set.
 *
 * Decimal fields are strings end to end. Nothing in this application parses them into `number`.
 */

export type DecimalString = string;

/* ------------------------------------------------------------------ identity */

export type UserStatus = "ACTIVE" | "BLOCKED" | "SUSPENDED";
export type UserRole = "USER" | "ADMIN";

export interface User {
  id: Uuid;
  email: string;
  displayName: string;
  status: UserStatus;
  roles: UserRole[];
  createdAt: IsoTimestamp;
  lastActiveAt: IsoTimestamp | null;
}

export interface AuthSession {
  accessToken: string;
  expiresIn: number;
  tokenType: string;
  user: User;
}

export interface UserEnvelope {
  user: User;
}

export interface LogoutResult {
  loggedOut: boolean;
}

export interface LoginRequest {
  email: string;
  password: string;
}

export interface RegisterRequest {
  email: string;
  password: string;
  displayName: string;
}

/* -------------------------------------------------------------------- market */

export type InstrumentStatus = "ACTIVE" | "SUSPENDED" | "DELISTED";
export type ContractType = "PERPETUAL";
export type MarginMode = "ISOLATED" | "CROSS";

export interface Instrument {
  id: Uuid;
  symbol: string;
  baseAsset: string;
  quoteAsset: string;
  contractType: ContractType;
  status: InstrumentStatus;
  priceTickSize: DecimalString;
  quantityStepSize: DecimalString;
  minQuantity: DecimalString;
  minNotional: DecimalString;
  maxLeverage: number;
  contractMultiplier: DecimalString;
  marginModeSupport: MarginMode[];
  launchAt: IsoTimestamp | null;
}

export type PriceSource = "MARK" | "LAST" | "NONE";

export interface MarketPrice {
  instrumentId: Uuid;
  symbol: string;
  lastPrice: DecimalString | null;
  markPrice: DecimalString | null;
  priceSource: PriceSource;
  updatedAt: IsoTimestamp;
  isStale: boolean;
}

export type MarketOperationalStatus = "OPERATIONAL" | "DEGRADED" | "UNAVAILABLE";

export interface MarketStatus {
  status: MarketOperationalStatus;
  provider: string;
  lastUpdateAt: IsoTimestamp | null;
  tradingEnabled: boolean;
}

/* ------------------------------------------------------------------- account */

export type AccountStatus = "ACTIVE" | "FROZEN";

export interface Account {
  id: Uuid;
  userId: Uuid;
  status: AccountStatus;
  settlementAsset: string;
  createdAt: IsoTimestamp;
}

export interface Balance {
  settlementAsset: string;
  collateralBalance: DecimalString;
  reservedMargin: DecimalString;
  unrealizedPnl: DecimalString;
  equity: DecimalString;
  freeMargin: DecimalString;
  realizedPnlTotal: DecimalString;
  asOf: IsoTimestamp;
  priceSource: PriceSource;
}

export type LedgerAccountType = "COLLATERAL" | "RESERVED_MARGIN" | "REALIZED_PNL";

export type LedgerEntryType =
  | "INITIAL_GRANT"
  | "MARGIN_RESERVE"
  | "MARGIN_RELEASE"
  | "REALIZED_PNL"
  | "FEE"
  | "FUNDING"
  | "LIQUIDATION_ADJUSTMENT"
  | "CORRECTION";

export type LedgerReferenceType =
  "ORDER" | "TRADE" | "POSITION" | "FUNDING_ROUND" | "ADMIN_ADJUSTMENT";

export interface LedgerEntry {
  id: Uuid;
  transactionId: Uuid;
  accountType: LedgerAccountType;
  entryType: LedgerEntryType;
  amount: DecimalString;
  asset: string;
  referenceType: LedgerReferenceType | null;
  referenceId: Uuid | null;
  description: string | null;
  postedAt: IsoTimestamp;
}

/* ------------------------------------------------------------------- trading */

export type OrderType =
  "MARKET" | "LIMIT" | "STOP_MARKET" | "STOP_LIMIT" | "TAKE_PROFIT_MARKET" | "TAKE_PROFIT_LIMIT";

export type OrderSide = "BUY" | "SELL";
export type PositionSide = "LONG" | "SHORT" | "BOTH";

export type OrderStatus =
  "PENDING_TRIGGER" | "OPEN" | "PARTIALLY_FILLED" | "FILLED" | "CANCELED" | "REJECTED" | "EXPIRED";

export type TimeInForce = "GTC" | "IOC" | "FOK";
export type TriggerBy = "MARK_PRICE" | "LAST_PRICE";

export interface ProtectiveOrderConfig {
  triggerPrice: DecimalString;
  triggerBy: TriggerBy;
  price: DecimalString | null;
  quantity: DecimalString | null;
  isActive: boolean;
  resultingOrderId: Uuid | null;
}

export interface Order {
  id: Uuid;
  clientOrderId: string | null;
  instrumentId: Uuid;
  symbol: string;
  type: OrderType;
  side: OrderSide;
  positionSide: PositionSide;
  status: OrderStatus;
  price: DecimalString | null;
  triggerPrice: DecimalString | null;
  triggerBy: TriggerBy | null;
  quantity: DecimalString;
  filledQuantity: DecimalString;
  averageFillPrice: DecimalString | null;
  reduceOnly: boolean;
  timeInForce: TimeInForce;
  leverage: number | null;
  marginMode: MarginMode | null;
  takeProfit: ProtectiveOrderConfig | null;
  stopLoss: ProtectiveOrderConfig | null;
  rejectionReason: string | null;
  createdAt: IsoTimestamp;
  updatedAt: IsoTimestamp;
  canceledAt: IsoTimestamp | null;
  filledAt: IsoTimestamp | null;
  version: number;
}

export type LiquidityRole = "MAKER" | "TAKER";

export interface Fill {
  id: Uuid;
  orderId: Uuid;
  positionId: Uuid | null;
  instrumentId: Uuid;
  symbol: string;
  side: OrderSide;
  price: DecimalString;
  quantity: DecimalString;
  notional: DecimalString;
  fee: DecimalString;
  feeAsset: string;
  feeRate: DecimalString;
  liquidityRole: LiquidityRole;
  realizedPnl: DecimalString | null;
  executedAt: IsoTimestamp;
}

export type PositionStatus = "OPEN" | "CLOSED" | "LIQUIDATING" | "LIQUIDATED";
export type PositionDirection = "LONG" | "SHORT";

export interface Position {
  id: Uuid;
  instrumentId: Uuid;
  symbol: string;
  side: PositionDirection;
  status: PositionStatus;
  quantity: DecimalString;
  entryPrice: DecimalString;
  markPrice: DecimalString | null;
  notional: DecimalString;
  leverage: number;
  marginMode: MarginMode;
  isolatedMargin: DecimalString | null;
  liquidationPrice: DecimalString | null;
  unrealizedPnl: DecimalString;
  realizedPnl: DecimalString;
  maintenanceMargin: DecimalString;
  openedAt: IsoTimestamp;
  updatedAt: IsoTimestamp;
  closedAt: IsoTimestamp | null;
  version: number;
}

export interface ClosePositionResult {
  order: Order;
  position: Position;
  fill: Fill | null;
}

/** Request-side protective order: only the trigger is mandatory; the rest falls back server-side. */
export interface ProtectiveOrderInput {
  triggerPrice: DecimalString;
  triggerBy: TriggerBy;
  price?: DecimalString | null;
  quantity?: DecimalString | null;
}

export interface CreateOrderRequest {
  clientOrderId: string;
  instrumentId: Uuid;
  type: OrderType;
  side: OrderSide;
  positionSide?: PositionSide;
  quantity: DecimalString;
  price?: DecimalString;
  triggerPrice?: DecimalString;
  triggerBy?: TriggerBy;
  reduceOnly?: boolean;
  timeInForce?: TimeInForce;
  leverage?: number;
  marginMode?: MarginMode;
  takeProfit?: ProtectiveOrderInput;
  stopLoss?: ProtectiveOrderInput;
}

export interface ClosePositionRequest {
  reason: string | null;
}

/* -------------------------------------------------------------- subscriptions */

export interface PlanFeature {
  featureKey: string;
  limitValue?: DecimalString;
  limitUnit?: string;
}

export interface Plan {
  id: Uuid;
  code: string;
  name: string;
  description: string | null;
  features: PlanFeature[];
  isDefault: boolean;
}

export type SubscriptionStatus = "ACTIVE" | "CANCELED" | "EXPIRED";

export interface Subscription {
  plan: Plan;
  status: SubscriptionStatus;
  startedAt: IsoTimestamp;
  currentPeriodEnd: IsoTimestamp | null;
}

export type EntitlementSource = "PLAN" | "FLAG" | "DEFAULT";

export interface Entitlement {
  featureKey: string;
  allowed: boolean;
  source: EntitlementSource;
  reason: string | null;
}

/* --------------------------------------------------------------------- admin */

export interface AdminUserSummary extends User {
  balance: Balance | null;
  openPositionCount: number;
  openOrderCount: number;
  lastActivityAt: IsoTimestamp | null;
  blockedAt: IsoTimestamp | null;
  blockedReason: string | null;
}

export interface AdminUserDetail extends AdminUserSummary {
  positions: Position[];
  recentOrders: Order[];
}

export interface EventRecord {
  eventId: Uuid;
  eventType: string;
  schemaVersion: number;
  aggregateType: string;
  aggregateId: string;
  aggregateVersion: number;
  sequence: number;
  userId: Uuid | null;
  occurredAt: IsoTimestamp;
  recordedAt: IsoTimestamp;
  correlationId: string | null;
  causationId: string | null;
  payload: Record<string, unknown>;
}

export interface AdminOrder extends Order {
  userId: Uuid;
  userEmail: string;
}

export interface AdminPosition extends Position {
  userId: Uuid;
  userStatus: UserStatus;
}

export interface AdminFill extends Fill {
  userId: Uuid;
  userEmail: string;
}

export interface TradeStats {
  window: { from: IsoTimestamp; to: IsoTimestamp };
  totalVolume: DecimalString;
  totalFills: number;
  totalFees: DecimalString;
  activeUsers: number;
  openPositions: number;
  openOrderCount: number;
}

export interface AdminAction {
  id: Uuid;
  actorUserId: Uuid;
  actorEmail: string;
  action: string;
  targetType: string;
  targetId: string | null;
  outcome: "SUCCESS" | "FAILURE" | "DENIED";
  reason: string | null;
  correlationId: string | null;
  metadata: Record<string, unknown>;
  occurredAt: IsoTimestamp;
  recordedAt: IsoTimestamp;
}

export type DependencyStatus = "OK" | "DEGRADED" | "DOWN";

export interface SystemStatus {
  database: { status: DependencyStatus; latencyMs: number };
  marketData: {
    status: DependencyStatus;
    provider: string;
    lastUpdateAt: IsoTimestamp | null;
    stalenessSeconds: number;
  };
  tradingEnabled: boolean;
  appVersion: string;
  serverTime: IsoTimestamp;
  uptimeSeconds: number;
}

export type ErrorSeverity = "DEBUG" | "INFO" | "WARNING" | "ERROR" | "CRITICAL";

export interface ErrorRecord {
  id: Uuid;
  severity: ErrorSeverity;
  message: string;
  errorCode: string | null;
  requestId: string | null;
  correlationId: string | null;
  userId: string | null;
  occurredAt: IsoTimestamp;
  metadata: Record<string, unknown>;
}

export interface FeatureFlag {
  key: string;
  description: string;
  enabled: boolean;
  defaultEnabled: boolean;
  updatedAt: IsoTimestamp;
  updatedBy: string | null;
}

/**
 * Demo-only market data that the contract does not define yet.
 * See `frontend/change-requests/2026-10-30-market-chart-and-depth.md`.
 * Only the mock adapter returns these; the real adapter cannot fabricate them.
 */
export interface DemoCandle {
  time: IsoTimestamp;
  open: DecimalString;
  high: DecimalString;
  low: DecimalString;
  close: DecimalString;
  volume: DecimalString;
}

export interface DemoDepthLevel {
  price: DecimalString;
  quantity: DecimalString;
}

export interface DemoOrderBook {
  bids: DemoDepthLevel[];
  asks: DemoDepthLevel[];
}

export interface DemoMarketStats {
  change24hPercent: DecimalString;
  high24h: DecimalString;
  low24h: DecimalString;
  volume24h: DecimalString;
}
