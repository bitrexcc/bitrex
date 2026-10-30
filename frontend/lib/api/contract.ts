import type { Paginated } from "@/types/api";
import type {
  Account,
  AdminAction,
  AdminFill,
  AdminOrder,
  AdminPosition,
  AdminUserDetail,
  AdminUserSummary,
  AuthSession,
  Balance,
  ClosePositionRequest,
  ClosePositionResult,
  CreateOrderRequest,
  DemoCandle,
  DemoMarketStats,
  DemoOrderBook,
  Entitlement,
  ErrorRecord,
  ErrorSeverity,
  EventRecord,
  FeatureFlag,
  Fill,
  Instrument,
  InstrumentStatus,
  LedgerEntry,
  LedgerEntryType,
  LedgerReferenceType,
  LogoutResult,
  LoginRequest,
  MarketPrice,
  MarketStatus,
  Order,
  OrderStatus,
  OrderType,
  Plan,
  Position,
  PositionStatus,
  RegisterRequest,
  Subscription,
  SystemStatus,
  TradeStats,
  UserEnvelope,
  UserStatus,
} from "@/types/contract";

/** Pagination + filter parameters shared by every documented collection endpoint. */
export interface PageQuery {
  limit?: number;
  cursor?: string;
}

export interface InstrumentQuery extends PageQuery {
  status?: InstrumentStatus[];
  q?: string;
}

export interface PriceQuery {
  instrumentIds?: string[];
}

export interface LedgerQuery extends PageQuery {
  from?: string;
  to?: string;
  entryType?: LedgerEntryType[];
  referenceType?: LedgerReferenceType;
}

export interface OrderQuery extends PageQuery {
  status?: OrderStatus[];
  instrumentId?: string;
  clientOrderId?: string;
  from?: string;
  to?: string;
}

export interface PositionQuery extends PageQuery {
  status?: PositionStatus[];
  instrumentId?: string;
}

export interface TradeQuery extends PageQuery {
  orderId?: string;
  positionId?: string;
  instrumentId?: string;
  from?: string;
  to?: string;
}

export interface AdminUsersQuery extends PageQuery {
  q?: string;
  status?: UserStatus[];
  hasOpenPositions?: boolean;
  registeredFrom?: string;
  registeredTo?: string;
}

export interface AdminEventsQuery extends PageQuery {
  eventType?: string[];
  userId?: string;
  aggregateType?: string;
  aggregateId?: string;
  correlationId?: string;
  eventId?: string;
  from?: string;
  to?: string;
}

export interface AdminOrdersQuery extends PageQuery {
  userId?: string;
  instrumentId?: string;
  status?: OrderStatus[];
  type?: OrderType;
  from?: string;
  to?: string;
}

export interface AdminPositionsQuery extends PageQuery {
  status?: PositionStatus[];
  userId?: string;
  instrumentId?: string;
}

export interface AdminTradesQuery extends PageQuery {
  userId?: string;
  instrumentId?: string;
  orderId?: string;
  from?: string;
  to?: string;
}

export interface TradeStatsQuery {
  from?: string;
  to?: string;
  instrumentId?: string;
}

export interface AdminErrorsQuery extends PageQuery {
  severity?: ErrorSeverity[];
  from?: string;
  to?: string;
  requestId?: string;
  correlationId?: string;
}

export interface AdminActionsQuery extends PageQuery {
  actorUserId?: string;
  targetType?: string;
  targetId?: string;
  action?: string[];
  outcome?: string[];
  correlationId?: string;
  from?: string;
  to?: string;
}

export interface BlockUserRequest {
  reason: string;
}

export interface UpdateFeatureFlagRequest {
  enabled: boolean;
  reason: string;
}

/**
 * Demo-only market data. `docs/API.md` defines no candle, depth, or 24h-statistics endpoint, so the
 * real HTTP adapter has no way to provide these and reports `demo: null`. Only the explicit mock
 * adapter returns them, and the UI labels them as demo values.
 *
 * Change request: `frontend/change-requests/2026-10-30-market-chart-and-depth.md`.
 */
export interface DemoExtras {
  candles(params: { symbol: string; timeframe: string }): Promise<DemoCandle[]>;
  orderBook(symbol: string): Promise<DemoOrderBook>;
  stats(symbol: string): Promise<DemoMarketStats>;
}

export type { ClosePositionRequest, CreateOrderRequest } from "@/types/contract";

export interface BitrexApi {
  readonly mode: "api" | "mock";
  /** Non-null only in mock mode; never used to render data as if it were real. */
  readonly demo: DemoExtras | null;

  auth: {
    login(request: LoginRequest): Promise<AuthSession>;
    register(request: RegisterRequest): Promise<UserEnvelope>;
    logout(): Promise<LogoutResult>;
    refresh(): Promise<AuthSession>;
    me(): Promise<UserEnvelope>;
  };

  market: {
    instruments(query?: InstrumentQuery): Promise<Paginated<Instrument>>;
    prices(query?: PriceQuery): Promise<Paginated<MarketPrice>>;
    status(): Promise<MarketStatus>;
  };

  account: {
    get(): Promise<Account>;
    balance(): Promise<Balance>;
    ledger(query?: LedgerQuery): Promise<Paginated<LedgerEntry>>;
  };

  orders: {
    create(request: CreateOrderRequest, idempotencyKey: string): Promise<Order>;
    list(query?: OrderQuery): Promise<Paginated<Order>>;
    get(orderId: string): Promise<Order>;
    cancel(orderId: string): Promise<Order>;
  };

  positions: {
    list(query?: PositionQuery): Promise<Paginated<Position>>;
    get(positionId: string): Promise<Position>;
    close(
      positionId: string,
      request: ClosePositionRequest,
      idempotencyKey: string,
    ): Promise<ClosePositionResult>;
  };

  trades: {
    list(query?: TradeQuery): Promise<Paginated<Fill>>;
  };

  plans: {
    list(): Promise<Paginated<Plan>>;
    subscription(): Promise<Subscription>;
    entitlements(): Promise<Paginated<Entitlement>>;
  };

  admin: {
    users(query?: AdminUsersQuery): Promise<Paginated<AdminUserSummary>>;
    user(userId: string): Promise<AdminUserDetail>;
    blockUser(
      userId: string,
      request: BlockUserRequest,
      idempotencyKey: string,
    ): Promise<AdminUserSummary>;
    unblockUser(
      userId: string,
      request: BlockUserRequest,
      idempotencyKey: string,
    ): Promise<AdminUserSummary>;
    events(query?: AdminEventsQuery): Promise<Paginated<EventRecord>>;
    orders(query?: AdminOrdersQuery): Promise<Paginated<AdminOrder>>;
    positions(query?: AdminPositionsQuery): Promise<Paginated<AdminPosition>>;
    trades(query?: AdminTradesQuery): Promise<Paginated<AdminFill>>;
    tradeStats(query?: TradeStatsQuery): Promise<TradeStats>;
    systemStatus(): Promise<SystemStatus>;
    systemErrors(query?: AdminErrorsQuery): Promise<Paginated<ErrorRecord>>;
    featureFlags(): Promise<Paginated<FeatureFlag>>;
    updateFeatureFlag(
      key: string,
      request: UpdateFeatureFlagRequest,
      idempotencyKey: string,
    ): Promise<FeatureFlag>;
    actions(query?: AdminActionsQuery): Promise<Paginated<AdminAction>>;
  };
}
