import type { Paginated } from "@/types/api";
import type {
  AdminAction,
  AdminFill,
  AdminOrder,
  AdminPosition,
  AdminUserDetail,
  AdminUserSummary,
  AuthSession,
  Balance,
  ClosePositionResult,
  CreateOrderRequest,
  DemoCandle,
  DemoMarketStats,
  DemoOrderBook,
  Entitlement,
  ErrorRecord,
  ErrorSeverity,
  FeatureFlag,
  Fill,
  LedgerEntry,
  LoginRequest,
  LogoutResult,
  MarketPrice,
  Order,
  Plan,
  Position,
  RegisterRequest,
  Subscription,
  SystemStatus,
  TradeStats,
  User,
  UserEnvelope,
  UserStatus,
} from "@/types/contract";
import type {
  AdminActionsQuery,
  AdminErrorsQuery,
  AdminEventsQuery,
  AdminOrdersQuery,
  AdminPositionsQuery,
  AdminTradesQuery,
  AdminUsersQuery,
  BitrexApi,
  BlockUserRequest,
  InstrumentQuery,
  LedgerQuery,
  OrderQuery,
  PageQuery,
  PositionQuery,
  TradeQuery,
  TradeStatsQuery,
  UpdateFeatureFlagRequest,
} from "../contract";
import { ApiError } from "../errors";
import {
  BASE_PRICES,
  DEMO_ACCOUNT,
  DEMO_ADMIN,
  DEMO_ADMIN_ACTIONS,
  DEMO_ADMIN_FILLS,
  DEMO_ADMIN_ORDERS,
  DEMO_ADMIN_POSITIONS,
  DEMO_BALANCE,
  DEMO_CREDENTIALS,
  DEMO_ENTITLEMENTS,
  DEMO_ERRORS,
  DEMO_FEATURE_FLAGS,
  DEMO_FILLS,
  DEMO_LEDGER,
  DEMO_MARKET_STATUS,
  DEMO_ORDERS,
  DEMO_PLAN,
  DEMO_POSITIONS,
  DEMO_SUBSCRIPTION,
  DEMO_SYSTEM_STATUS,
  DEMO_TRADE_STATS,
  DEMO_TRADER,
  INSTRUMENTS,
  MARKET_STATS,
  demoCandles,
  demoOrderBook,
  demoTimelineEvents,
  iso,
  marketPrices,
  demoAdminUsers,
} from "./fixtures";

const SESSION_KEY = "bitrex.demo.session";
const DEMO_TOKEN = "demo-session-token-not-a-jwt";

function sessionEmail(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(SESSION_KEY);
  } catch {
    return null;
  }
}

function setSessionEmail(email: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (email) window.sessionStorage.setItem(SESSION_KEY, email);
    else window.sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // Storage can be unavailable (private mode); the demo session then lasts for this page only.
  }
}

function fail(status: number, code: string, message: string): never {
  throw new ApiError({ status, code, message, requestId: `demo-req-${Date.now()}` });
}

async function delay(): Promise<void> {
  if (process.env.NODE_ENV === "test") return;
  await new Promise((resolve) => setTimeout(resolve, 140));
}

function encodeCursor(offset: number): string {
  return window.btoa(`v1:${offset}`);
}

function decodeCursor(cursor: string): number {
  try {
    const raw = window.atob(cursor);
    if (!raw.startsWith("v1:")) throw new Error("bad cursor");
    const offset = Number(raw.slice(3));
    if (!Number.isInteger(offset) || offset < 0) throw new Error("bad cursor");
    return offset;
  } catch {
    return fail(400, "INVALID_CURSOR", "The pagination cursor is malformed.");
  }
}

function paginate<T>(rows: T[], query: PageQuery = {}): Paginated<T> {
  const limit = Math.min(Math.max(query.limit ?? 50, 1), 200);
  const offset = query.cursor ? decodeCursor(query.cursor) : 0;
  const data = rows.slice(offset, offset + limit);
  const nextOffset = offset + data.length;
  const hasMore = nextOffset < rows.length;
  return {
    data,
    pagination: {
      limit,
      hasMore,
      nextCursor: hasMore ? encodeCursor(nextOffset) : null,
    },
  };
}

function currentUser(users: User[]): User {
  const email = sessionEmail();
  const user = users.find((candidate) => candidate.email === email);
  if (!user)
    fail(401, "UNAUTHENTICATED", "No demo session is active. Sign in with a demo account.");
  return user;
}

function requireAdmin(users: User[]): User {
  const user = currentUser(users);
  if (!user.roles.includes("ADMIN")) {
    fail(403, "ADMIN_REQUIRED", "This endpoint requires the admin role.");
  }
  return user;
}

function matches(haystack: string, needle: string | undefined): boolean {
  if (!needle) return true;
  return haystack.toLowerCase().includes(needle.trim().toLowerCase());
}

function inWindow(timestamp: string, from?: string, to?: string): boolean {
  if (from && timestamp < from) return false;
  if (to && timestamp >= to) return false;
  return true;
}

function sessionFor(user: User): AuthSession {
  return { accessToken: DEMO_TOKEN, expiresIn: 900, tokenType: "Bearer", user };
}

function balanceFor(userId: string): Balance | null {
  if (userId === DEMO_TRADER.id) return { ...DEMO_BALANCE, asOf: iso(-2_000) };
  if (userId === DEMO_ADMIN.id) {
    return {
      ...DEMO_BALANCE,
      collateralBalance: "15000.00",
      reservedMargin: "0.00",
      unrealizedPnl: "0.00",
      equity: "15000.00",
      freeMargin: "15000.00",
      realizedPnlTotal: "0.00",
      asOf: iso(-2_000),
    };
  }
  return null;
}

/**
 * Explicit mock adapter.
 *
 * It is a deterministic demo server, not a trading engine: orders are accepted into a demo list, no
 * matching, margin, liquidation or PnL logic runs here. Every surface renders a DEMO banner, and the
 * configuration refuses this adapter in a production build unless explicitly allowed.
 */
export function createMockApi(): BitrexApi {
  const summaries: AdminUserSummary[] = demoAdminUsers();
  const users: User[] = [DEMO_TRADER, DEMO_ADMIN, ...summaries.slice(2)];
  const credentials = new Map<string, string>([
    [DEMO_CREDENTIALS.trader.email, DEMO_CREDENTIALS.trader.password],
    [DEMO_CREDENTIALS.admin.email, DEMO_CREDENTIALS.admin.password],
  ]);
  const orders: Order[] = DEMO_ORDERS.map((order) => ({ ...order }));
  const positions: Position[] = DEMO_POSITIONS.map((position) => ({ ...position }));
  const fills: Fill[] = DEMO_FILLS.map((fill) => ({ ...fill }));
  const ledger: LedgerEntry[] = DEMO_LEDGER.map((entry) => ({ ...entry }));
  const flags: FeatureFlag[] = DEMO_FEATURE_FLAGS.map((flag) => ({ ...flag }));
  const events = demoTimelineEvents(42);
  const actions: AdminAction[] = DEMO_ADMIN_ACTIONS.map((action) => ({ ...action }));

  function activeUser(): User {
    return currentUser(users);
  }

  return {
    mode: "mock",
    demo: {
      async candles({ symbol, timeframe }): Promise<DemoCandle[]> {
        await delay();
        return demoCandles(symbol, timeframe);
      },
      async orderBook(symbol): Promise<DemoOrderBook> {
        await delay();
        return demoOrderBook(symbol);
      },
      async stats(symbol): Promise<DemoMarketStats> {
        await delay();
        return (
          MARKET_STATS[symbol] ?? {
            change24hPercent: "0.00",
            high24h: BASE_PRICES[symbol] ?? "0",
            low24h: BASE_PRICES[symbol] ?? "0",
            volume24h: "0",
          }
        );
      },
    },

    auth: {
      async login(request: LoginRequest): Promise<AuthSession> {
        await delay();
        const email = request.email.trim().toLowerCase();
        const expected = credentials.get(email);
        if (!expected || expected !== request.password) {
          fail(401, "INVALID_CREDENTIALS", "Email or password is incorrect.");
        }
        const user = users.find((candidate) => candidate.email === email);
        if (!user) fail(401, "INVALID_CREDENTIALS", "Email or password is incorrect.");
        if (user.status === "BLOCKED") {
          fail(403, "ACCOUNT_BLOCKED", "This account is blocked. Contact an administrator.");
        }
        setSessionEmail(email);
        return sessionFor(user);
      },

      async register(request: RegisterRequest): Promise<UserEnvelope> {
        await delay();
        const email = request.email.trim().toLowerCase();
        if (credentials.has(email)) {
          fail(409, "EMAIL_ALREADY_REGISTERED", "That email is already registered.");
        }
        const user: User = {
          id: crypto.randomUUID(),
          email,
          displayName: request.displayName.trim(),
          status: "ACTIVE",
          roles: ["USER"],
          createdAt: iso(0),
          lastActiveAt: null,
        };
        users.push(user);
        credentials.set(email, request.password);
        return { user };
      },

      async logout(): Promise<LogoutResult> {
        await delay();
        setSessionEmail(null);
        return { loggedOut: true };
      },

      async refresh(): Promise<AuthSession> {
        await delay();
        const email = sessionEmail();
        const user = users.find((candidate) => candidate.email === email);
        if (!user) fail(401, "INVALID_TOKEN", "No refreshable demo session.");
        if (user.status === "BLOCKED") {
          fail(403, "ACCOUNT_BLOCKED", "This account is blocked.");
        }
        return sessionFor(user);
      },

      async me(): Promise<UserEnvelope> {
        await delay();
        return { user: activeUser() };
      },
    },

    market: {
      async instruments(query: InstrumentQuery = {}) {
        await delay();
        const filtered = INSTRUMENTS.filter((instrument) => {
          if (
            query.status &&
            query.status.length > 0 &&
            !query.status.includes(instrument.status)
          ) {
            return false;
          }
          return query.q ? instrument.symbol.startsWith(query.q.toUpperCase()) : true;
        });
        return paginate(filtered, query);
      },
      async prices(): Promise<Paginated<MarketPrice>> {
        await delay();
        return {
          data: marketPrices(),
          pagination: { limit: 50, hasMore: false, nextCursor: null },
        };
      },
      async status() {
        await delay();
        return DEMO_MARKET_STATUS;
      },
    },

    account: {
      async get() {
        await delay();
        activeUser();
        return DEMO_ACCOUNT;
      },
      async balance() {
        await delay();
        const user = activeUser();
        const balance = balanceFor(user.id);
        if (!balance) fail(404, "NOT_FOUND", "No virtual account exists for this user.");
        return balance;
      },
      async ledger(query: LedgerQuery = {}) {
        await delay();
        activeUser();
        const filtered = ledger
          .filter((entry) => (query.entryType ? query.entryType.includes(entry.entryType) : true))
          .filter((entry) =>
            query.referenceType ? entry.referenceType === query.referenceType : true,
          )
          .filter((entry) => inWindow(entry.postedAt, query.from, query.to))
          .sort((a, b) => (a.postedAt < b.postedAt ? 1 : -1));
        return paginate(filtered, query);
      },
    },

    orders: {
      async create(request: CreateOrderRequest): Promise<Order> {
        await delay();
        const user = activeUser();
        const instrument = INSTRUMENTS.find((candidate) => candidate.id === request.instrumentId);
        if (!instrument) fail(404, "NOT_FOUND", "Unknown instrument.");
        if (orders.some((order) => order.clientOrderId === request.clientOrderId)) {
          fail(409, "DUPLICATE_CLIENT_ORDER_ID", "clientOrderId was already used.");
        }
        const isMarket = request.type === "MARKET";
        const needsTrigger =
          request.type.startsWith("STOP") || request.type.startsWith("TAKE_PROFIT");
        const price = request.price ?? BASE_PRICES[instrument.symbol] ?? null;
        const now = iso(0);
        const order: Order = {
          id: crypto.randomUUID(),
          clientOrderId: request.clientOrderId,
          instrumentId: instrument.id,
          symbol: instrument.symbol,
          type: request.type,
          side: request.side,
          positionSide: request.positionSide ?? (request.side === "BUY" ? "LONG" : "SHORT"),
          status: needsTrigger ? "PENDING_TRIGGER" : isMarket ? "FILLED" : "OPEN",
          price: request.type.includes("LIMIT") ? price : null,
          triggerPrice: request.triggerPrice ?? null,
          triggerBy: request.triggerBy ?? (needsTrigger ? "MARK_PRICE" : null),
          quantity: request.quantity,
          filledQuantity: isMarket ? request.quantity : "0",
          averageFillPrice: isMarket ? price : null,
          reduceOnly: request.reduceOnly ?? false,
          timeInForce: request.timeInForce ?? "GTC",
          leverage: request.leverage ?? null,
          marginMode: request.marginMode ?? "ISOLATED",
          takeProfit: request.takeProfit
            ? {
                ...request.takeProfit,
                price: request.takeProfit.price ?? null,
                quantity: request.takeProfit.quantity ?? null,
                isActive: true,
                resultingOrderId: null,
              }
            : null,
          stopLoss: request.stopLoss
            ? {
                ...request.stopLoss,
                price: request.stopLoss.price ?? null,
                quantity: request.stopLoss.quantity ?? null,
                isActive: true,
                resultingOrderId: null,
              }
            : null,
          rejectionReason: null,
          createdAt: now,
          updatedAt: now,
          canceledAt: null,
          filledAt: isMarket ? now : null,
          version: 1,
        };
        orders.unshift(order);
        if (isMarket && price) {
          fills.unshift({
            id: crypto.randomUUID(),
            orderId: order.id,
            positionId: null,
            instrumentId: instrument.id,
            symbol: instrument.symbol,
            side: order.side,
            price,
            quantity: order.quantity,
            notional: "0.00",
            fee: "0.00",
            feeAsset: instrument.quoteAsset,
            feeRate: "0",
            liquidityRole: "TAKER",
            realizedPnl: null,
            executedAt: now,
          });
        }
        events.unshift({
          eventId: crypto.randomUUID(),
          eventType: "order.accepted.v1",
          schemaVersion: 1,
          aggregateType: "ORDER",
          aggregateId: order.id,
          aggregateVersion: 1,
          sequence: (events[0]?.sequence ?? 1000) + 1,
          userId: user.id,
          occurredAt: now,
          recordedAt: now,
          correlationId: `demo-${order.id.slice(0, 8)}`,
          causationId: null,
          payload: { demo: true, symbol: instrument.symbol, type: order.type },
        });
        return order;
      },

      async list(query: OrderQuery = {}) {
        await delay();
        activeUser();
        const filtered = orders
          .filter((order) => (query.status ? query.status.includes(order.status) : true))
          .filter((order) =>
            query.instrumentId ? order.instrumentId === query.instrumentId : true,
          )
          .filter((order) =>
            query.clientOrderId ? order.clientOrderId === query.clientOrderId : true,
          )
          .filter((order) => inWindow(order.createdAt, query.from, query.to))
          .sort((a, b) => (a.createdAt < b.createdAt ? 1 : -1));
        return paginate(filtered, query);
      },

      async get(orderId: string) {
        await delay();
        activeUser();
        const order = orders.find((candidate) => candidate.id === orderId);
        if (!order) fail(404, "NOT_FOUND", "Order not found.");
        return order;
      },

      async cancel(orderId: string) {
        await delay();
        activeUser();
        const index = orders.findIndex((candidate) => candidate.id === orderId);
        const order = index >= 0 ? orders[index] : undefined;
        if (!order) fail(404, "NOT_FOUND", "Order not found.");
        if (!["OPEN", "PARTIALLY_FILLED", "PENDING_TRIGGER"].includes(order.status)) {
          fail(409, "ORDER_NOT_CANCELABLE", "This order is already in a terminal state.");
        }
        const canceled: Order = {
          ...order,
          status: "CANCELED",
          canceledAt: iso(0),
          updatedAt: iso(0),
          version: order.version + 1,
        };
        orders[index] = canceled;
        return canceled;
      },
    },

    positions: {
      async list(query: PositionQuery = {}) {
        await delay();
        activeUser();
        const statuses = query.status ?? ["OPEN"];
        const filtered = positions
          .filter((position) => statuses.includes(position.status))
          .filter((position) =>
            query.instrumentId ? position.instrumentId === query.instrumentId : true,
          )
          .sort((a, b) => (a.updatedAt < b.updatedAt ? 1 : -1));
        return paginate(filtered, query);
      },

      async get(positionId: string) {
        await delay();
        activeUser();
        const position = positions.find((candidate) => candidate.id === positionId);
        if (!position) fail(404, "NOT_FOUND", "Position not found.");
        return position;
      },

      async close(positionId: string): Promise<ClosePositionResult> {
        await delay();
        activeUser();
        const index = positions.findIndex((candidate) => candidate.id === positionId);
        const position = index >= 0 ? positions[index] : undefined;
        if (!position) fail(404, "NOT_FOUND", "Position not found.");
        if (position.status !== "OPEN") {
          fail(409, "POSITION_NOT_OPEN", "This position is no longer open.");
        }
        const now = iso(0);
        const price = position.markPrice ?? position.entryPrice;
        const closingOrder: Order = {
          id: crypto.randomUUID(),
          clientOrderId: `demo-close-${position.id.slice(0, 8)}`,
          instrumentId: position.instrumentId,
          symbol: position.symbol,
          type: "MARKET",
          side: position.side === "LONG" ? "SELL" : "BUY",
          positionSide: position.side,
          status: "FILLED",
          price: null,
          triggerPrice: null,
          triggerBy: null,
          quantity: position.quantity,
          filledQuantity: position.quantity,
          averageFillPrice: price,
          reduceOnly: true,
          timeInForce: "IOC",
          leverage: position.leverage,
          marginMode: position.marginMode,
          takeProfit: null,
          stopLoss: null,
          rejectionReason: null,
          createdAt: now,
          updatedAt: now,
          canceledAt: null,
          filledAt: now,
          version: 1,
        };
        const fill: Fill = {
          id: crypto.randomUUID(),
          orderId: closingOrder.id,
          positionId: position.id,
          instrumentId: position.instrumentId,
          symbol: position.symbol,
          side: closingOrder.side,
          price,
          quantity: position.quantity,
          notional: position.notional,
          fee: "0.00",
          feeAsset: "USDT",
          feeRate: "0",
          liquidityRole: "TAKER",
          realizedPnl: position.unrealizedPnl,
          executedAt: now,
        };
        const closed: Position = {
          ...position,
          status: "CLOSED",
          quantity: "0",
          unrealizedPnl: "0",
          closedAt: now,
          updatedAt: now,
          version: position.version + 1,
        };
        positions[index] = closed;
        orders.unshift(closingOrder);
        fills.unshift(fill);
        return { order: closingOrder, position: closed, fill };
      },
    },

    trades: {
      async list(query: TradeQuery = {}) {
        await delay();
        activeUser();
        const filtered = fills
          .filter((fill) => (query.orderId ? fill.orderId === query.orderId : true))
          .filter((fill) => (query.positionId ? fill.positionId === query.positionId : true))
          .filter((fill) => (query.instrumentId ? fill.instrumentId === query.instrumentId : true))
          .filter((fill) => inWindow(fill.executedAt, query.from, query.to))
          .sort((a, b) => (a.executedAt < b.executedAt ? 1 : -1));
        return paginate(filtered, query);
      },
    },

    plans: {
      async list(): Promise<Paginated<Plan>> {
        await delay();
        return { data: [DEMO_PLAN], pagination: { limit: 50, hasMore: false, nextCursor: null } };
      },
      async subscription(): Promise<Subscription> {
        await delay();
        activeUser();
        return DEMO_SUBSCRIPTION;
      },
      async entitlements(): Promise<Paginated<Entitlement>> {
        await delay();
        activeUser();
        return {
          data: DEMO_ENTITLEMENTS,
          pagination: { limit: 50, hasMore: false, nextCursor: null },
        };
      },
    },

    admin: {
      async users(query: AdminUsersQuery = {}) {
        await delay();
        requireAdmin(users);
        const rows = summaries
          .filter((user) => matches(`${user.email} ${user.displayName}`, query.q))
          .filter((user) => (query.status ? query.status.includes(user.status) : true))
          .filter((user) =>
            query.hasOpenPositions === undefined
              ? true
              : query.hasOpenPositions
                ? user.openPositionCount > 0
                : user.openPositionCount === 0,
          )
          .filter((user) => inWindow(user.createdAt, query.registeredFrom, query.registeredTo));
        return paginate(rows, query);
      },

      async user(userId: string): Promise<AdminUserDetail> {
        await delay();
        requireAdmin(users);
        const summary = summaries.find((user) => user.id === userId);
        if (!summary) fail(404, "NOT_FOUND", "User not found.");
        return {
          ...summary,
          balance: balanceFor(userId) ?? summary.balance,
          positions: DEMO_POSITIONS,
          recentOrders: DEMO_ORDERS.slice(0, 5),
        };
      },

      async blockUser(userId: string, request: BlockUserRequest) {
        await delay();
        const actor = requireAdmin(users);
        if (actor.id === userId) fail(403, "FORBIDDEN", "Admins cannot block themselves.");
        const user = users.find((candidate) => candidate.id === userId);
        if (!user) fail(404, "NOT_FOUND", "User not found.");
        user.status = "BLOCKED";
        actions.unshift({
          id: crypto.randomUUID(),
          actorUserId: actor.id,
          actorEmail: actor.email,
          action: "user.block",
          targetType: "USER",
          targetId: userId,
          outcome: "SUCCESS",
          reason: request.reason,
          correlationId: `demo-${Date.now()}`,
          metadata: { demo: true },
          occurredAt: iso(0),
          recordedAt: iso(0),
        });
        const summary = summaries.find((candidate) => candidate.id === userId);
        if (summary) {
          summary.status = "BLOCKED";
          summary.blockedAt = iso(0);
          summary.blockedReason = request.reason;
        }
        return {
          ...(summary as AdminUserSummary),
          status: "BLOCKED" as UserStatus,
          blockedAt: iso(0),
          blockedReason: request.reason,
        };
      },

      async unblockUser(userId: string, request: BlockUserRequest) {
        await delay();
        const actor = requireAdmin(users);
        const user = users.find((candidate) => candidate.id === userId);
        if (!user) fail(404, "NOT_FOUND", "User not found.");
        user.status = "ACTIVE";
        actions.unshift({
          id: crypto.randomUUID(),
          actorUserId: actor.id,
          actorEmail: actor.email,
          action: "user.unblock",
          targetType: "USER",
          targetId: userId,
          outcome: "SUCCESS",
          reason: request.reason,
          correlationId: `demo-${Date.now()}`,
          metadata: { demo: true },
          occurredAt: iso(0),
          recordedAt: iso(0),
        });
        const summary = summaries.find((candidate) => candidate.id === userId);
        if (summary) {
          summary.status = "ACTIVE";
          summary.blockedAt = null;
          summary.blockedReason = null;
        }
        return {
          ...(summary as AdminUserSummary),
          status: "ACTIVE" as UserStatus,
          blockedAt: null,
          blockedReason: null,
        };
      },

      async events(query: AdminEventsQuery = {}) {
        await delay();
        requireAdmin(users);
        const rows = events
          .filter((event) => (query.eventType ? query.eventType.includes(event.eventType) : true))
          .filter((event) => (query.userId ? event.userId === query.userId : true))
          .filter((event) =>
            query.aggregateType ? event.aggregateType === query.aggregateType : true,
          )
          .filter((event) => (query.aggregateId ? event.aggregateId === query.aggregateId : true))
          .filter((event) =>
            query.correlationId ? event.correlationId === query.correlationId : true,
          )
          .filter((event) => (query.eventId ? event.eventId === query.eventId : true))
          .filter((event) => inWindow(event.occurredAt, query.from, query.to))
          .sort((a, b) => b.sequence - a.sequence);
        return paginate(rows, query);
      },

      async orders(query: AdminOrdersQuery = {}) {
        await delay();
        requireAdmin(users);
        const rows: AdminOrder[] = DEMO_ADMIN_ORDERS.filter((order) =>
          query.status ? query.status.includes(order.status) : true,
        )
          .filter((order) => (query.userId ? order.userId === query.userId : true))
          .filter((order) =>
            query.instrumentId ? order.instrumentId === query.instrumentId : true,
          )
          .filter((order) => (query.type ? order.type === query.type : true))
          .filter((order) => inWindow(order.createdAt, query.from, query.to));
        return paginate(rows, query);
      },

      async positions(query: AdminPositionsQuery = {}) {
        await delay();
        requireAdmin(users);
        const statuses = query.status ?? ["OPEN"];
        const rows: AdminPosition[] = DEMO_ADMIN_POSITIONS.filter((position) =>
          statuses.includes(position.status),
        )
          .filter((position) => (query.userId ? position.userId === query.userId : true))
          .filter((position) =>
            query.instrumentId ? position.instrumentId === query.instrumentId : true,
          );
        return paginate(rows, query);
      },

      async trades(query: AdminTradesQuery = {}) {
        await delay();
        requireAdmin(users);
        const rows: AdminFill[] = DEMO_ADMIN_FILLS.filter((fill) =>
          query.userId ? fill.userId === query.userId : true,
        )
          .filter((fill) => (query.instrumentId ? fill.instrumentId === query.instrumentId : true))
          .filter((fill) => (query.orderId ? fill.orderId === query.orderId : true))
          .filter((fill) => inWindow(fill.executedAt, query.from, query.to));
        return paginate(rows, query);
      },

      async tradeStats(query: TradeStatsQuery = {}): Promise<TradeStats> {
        await delay();
        requireAdmin(users);
        return {
          ...DEMO_TRADE_STATS,
          window: { from: query.from ?? iso(-86_400_000), to: query.to ?? iso(0) },
        };
      },

      async systemStatus(): Promise<SystemStatus> {
        await delay();
        requireAdmin(users);
        return { ...DEMO_SYSTEM_STATUS, serverTime: iso(0) };
      },

      async systemErrors(query: AdminErrorsQuery = {}) {
        await delay();
        requireAdmin(users);
        const rows: ErrorRecord[] = DEMO_ERRORS.filter((error) =>
          query.severity ? query.severity.includes(error.severity as ErrorSeverity) : true,
        )
          .filter((error) => (query.requestId ? error.requestId === query.requestId : true))
          .filter((error) =>
            query.correlationId ? error.correlationId === query.correlationId : true,
          )
          .filter((error) => inWindow(error.occurredAt, query.from, query.to));
        return paginate(rows, query);
      },

      async featureFlags(): Promise<Paginated<FeatureFlag>> {
        await delay();
        requireAdmin(users);
        return {
          data: flags,
          pagination: { limit: 50, hasMore: false, nextCursor: null },
        };
      },

      async updateFeatureFlag(key: string, request: UpdateFeatureFlagRequest) {
        await delay();
        const actor = requireAdmin(users);
        const flag = flags.find((candidate) => candidate.key === key);
        if (!flag) fail(404, "NOT_FOUND", "Unknown feature flag.");
        flag.enabled = request.enabled;
        flag.updatedAt = iso(0);
        flag.updatedBy = actor.id;
        actions.unshift({
          id: crypto.randomUUID(),
          actorUserId: actor.id,
          actorEmail: actor.email,
          action: "feature_flag.update",
          targetType: "FEATURE_FLAG",
          targetId: key,
          outcome: "SUCCESS",
          reason: request.reason,
          correlationId: `demo-${Date.now()}`,
          metadata: { demo: true, enabled: request.enabled },
          occurredAt: iso(0),
          recordedAt: iso(0),
        });
        return { ...flag };
      },

      async actions(query: AdminActionsQuery = {}) {
        await delay();
        requireAdmin(users);
        const rows = actions
          .filter((action) => (query.action ? query.action.includes(action.action) : true))
          .filter((action) => (query.outcome ? query.outcome.includes(action.outcome) : true))
          .filter((action) => (query.targetId ? action.targetId === query.targetId : true))
          .filter((action) => (query.actorUserId ? action.actorUserId === query.actorUserId : true))
          .filter((action) => inWindow(action.occurredAt, query.from, query.to));
        return paginate(rows, query);
      },
    },
  };
}
