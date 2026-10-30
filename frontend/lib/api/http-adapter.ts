import { getConfig } from "@/lib/config/env";
import { clearAccessToken, getAccessToken, setAccessToken } from "@/lib/auth/token-store";
import type { AuthSession } from "@/types/contract";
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
  ClosePositionRequest,
  CreateOrderRequest,
  InstrumentQuery,
  LedgerQuery,
  OrderQuery,
  PositionQuery,
  PriceQuery,
  TradeQuery,
  TradeStatsQuery,
  UpdateFeatureFlagRequest,
} from "./contract";
import {
  API_PATHS,
  adminBlockUserPath,
  adminFeatureFlagPath,
  adminUnblockUserPath,
  adminUserPath,
  closePositionPath,
  orderPath,
  positionPath,
} from "./endpoints";
import { ApiError, apiErrorFromResponse, configurationError, networkError } from "./errors";

type QueryValue = string | number | boolean | null | undefined | Array<string | number>;

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Record<string, QueryValue>;
  auth?: boolean;
  idempotencyKey?: string;
  skipRefresh?: boolean;
  signal?: AbortSignal;
}

function buildQuery(query?: Record<string, QueryValue>): string {
  if (!query) return "";
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) params.append(key, String(item));
      continue;
    }
    params.append(key, String(value));
  }
  const serialised = params.toString();
  return serialised ? `?${serialised}` : "";
}

function resolveBaseUrl(): string {
  const { config, error } = getConfig();
  if (!config) {
    throw configurationError(error ?? "The frontend configuration is invalid.");
  }
  return config.apiBaseUrl;
}

let refreshInFlight: Promise<boolean> | null = null;

async function performRefresh(): Promise<boolean> {
  try {
    const session = await request<AuthSession>(API_PATHS.auth.refresh, {
      method: "POST",
      auth: false,
      skipRefresh: true,
    });
    setAccessToken(session.accessToken);
    return true;
  } catch {
    clearAccessToken();
    return false;
  } finally {
    refreshInFlight = null;
  }
}

/** Single-flight refresh: concurrent 401s share one refresh attempt (no token stampede). */
function refreshAccessToken(): Promise<boolean> {
  if (!refreshInFlight) {
    refreshInFlight = performRefresh();
  }
  return refreshInFlight;
}

async function readPayload(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new ApiError({
      status: response.status,
      code: "INVALID_RESPONSE",
      message: "The server returned a response that was not valid JSON.",
    });
  }
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const baseUrl = resolveBaseUrl();
  const url = `${baseUrl}${path}${buildQuery(options.query)}`;
  const isAuthPath = path.startsWith("/auth/");
  const credentials: RequestCredentials = isAuthPath ? "include" : "same-origin";
  const method = options.method ?? "GET";

  const send = async (): Promise<Response> => {
    const headers = new Headers({ Accept: "application/json" });
    if (options.body !== undefined) headers.set("Content-Type", "application/json");
    const token = getAccessToken();
    if (options.auth !== false && token) headers.set("Authorization", `Bearer ${token}`);
    if (options.idempotencyKey) headers.set("Idempotency-Key", options.idempotencyKey);

    try {
      return await fetch(url, {
        method,
        headers,
        credentials,
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
        signal: options.signal,
      });
    } catch (cause) {
      if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
      throw networkError();
    }
  };

  let response = await send();

  if (response.status === 401 && options.auth !== false && !options.skipRefresh) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      response = await send();
    }
  }

  const payload = await readPayload(response);

  if (!response.ok) {
    throw apiErrorFromResponse(response.status, payload);
  }

  return payload as T;
}

/** HTTP adapter for the documented contract. It never fabricates data on failure. */
export function createHttpApi(): BitrexApi {
  return {
    mode: "api",
    demo: null,

    auth: {
      async login(body) {
        const session = await request<AuthSession>(API_PATHS.auth.login, {
          method: "POST",
          body,
          auth: false,
          skipRefresh: true,
        });
        setAccessToken(session.accessToken);
        return session;
      },
      register(body) {
        return request(API_PATHS.auth.register, { method: "POST", body, auth: false });
      },
      async logout() {
        try {
          return await request(API_PATHS.auth.logout, { method: "POST" });
        } finally {
          clearAccessToken();
        }
      },
      async refresh() {
        const session = await request<AuthSession>(API_PATHS.auth.refresh, {
          method: "POST",
          auth: false,
          skipRefresh: true,
        });
        setAccessToken(session.accessToken);
        return session;
      },
      me() {
        return request(API_PATHS.auth.me);
      },
    },

    market: {
      instruments(query: InstrumentQuery = {}) {
        return request(API_PATHS.market.instruments, { query: { ...query } });
      },
      prices(query: PriceQuery = {}) {
        return request(API_PATHS.market.prices, { query: { instrumentIds: query.instrumentIds } });
      },
      status() {
        return request(API_PATHS.market.status);
      },
    },

    account: {
      get() {
        return request(API_PATHS.account.account);
      },
      balance() {
        return request(API_PATHS.account.balance);
      },
      ledger(query: LedgerQuery = {}) {
        return request(API_PATHS.account.ledger, { query: { ...query } });
      },
    },

    orders: {
      create(body: CreateOrderRequest, idempotencyKey: string) {
        return request(API_PATHS.orders.collection, {
          method: "POST",
          body,
          idempotencyKey,
        });
      },
      list(query: OrderQuery = {}) {
        return request(API_PATHS.orders.collection, { query: { ...query } });
      },
      get(orderId: string) {
        return request(orderPath(orderId));
      },
      cancel(orderId: string) {
        return request(orderPath(orderId), { method: "DELETE" });
      },
    },

    positions: {
      list(query: PositionQuery = {}) {
        return request(API_PATHS.positions.collection, { query: { ...query } });
      },
      get(positionId: string) {
        return request(positionPath(positionId));
      },
      close(positionId: string, body: ClosePositionRequest, idempotencyKey: string) {
        return request(closePositionPath(positionId), {
          method: "POST",
          body,
          idempotencyKey,
        });
      },
    },

    trades: {
      list(query: TradeQuery = {}) {
        return request(API_PATHS.trades.collection, { query: { ...query } });
      },
    },

    plans: {
      list() {
        return request(API_PATHS.plans.collection);
      },
      subscription() {
        return request(API_PATHS.subscription);
      },
      entitlements() {
        return request(API_PATHS.entitlements);
      },
    },

    admin: {
      users(query: AdminUsersQuery = {}) {
        return request(API_PATHS.admin.users, { query: { ...query } });
      },
      user(userId: string) {
        return request(adminUserPath(userId));
      },
      blockUser(userId: string, body: BlockUserRequest, idempotencyKey: string) {
        return request(adminBlockUserPath(userId), {
          method: "POST",
          body,
          idempotencyKey,
        });
      },
      unblockUser(userId: string, body: BlockUserRequest, idempotencyKey: string) {
        return request(adminUnblockUserPath(userId), {
          method: "POST",
          body,
          idempotencyKey,
        });
      },
      events(query: AdminEventsQuery = {}) {
        return request(API_PATHS.admin.events, { query: { ...query } });
      },
      orders(query: AdminOrdersQuery = {}) {
        return request(API_PATHS.admin.orders, { query: { ...query } });
      },
      positions(query: AdminPositionsQuery = {}) {
        return request(API_PATHS.admin.positions, { query: { ...query } });
      },
      trades(query: AdminTradesQuery = {}) {
        return request(API_PATHS.admin.trades, { query: { ...query } });
      },
      tradeStats(query: TradeStatsQuery = {}) {
        return request(API_PATHS.admin.tradeStats, { query: { ...query } });
      },
      systemStatus() {
        return request(API_PATHS.admin.systemStatus);
      },
      systemErrors(query: AdminErrorsQuery = {}) {
        return request(API_PATHS.admin.systemErrors, { query: { ...query } });
      },
      featureFlags() {
        return request(API_PATHS.admin.featureFlags);
      },
      updateFeatureFlag(key: string, body: UpdateFeatureFlagRequest, idempotencyKey: string) {
        return request(adminFeatureFlagPath(key), {
          method: "PATCH",
          body,
          idempotencyKey,
        });
      },
      actions(query: AdminActionsQuery = {}) {
        return request(API_PATHS.admin.actions, { query: { ...query } });
      },
    },
  };
}
