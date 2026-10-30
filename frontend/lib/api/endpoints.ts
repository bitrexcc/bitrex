/**
 * Documented API paths (`docs/API.md` §8). Every path here appears in the contract.
 * Nothing in this application may call a path that is not listed in this module.
 */
export const API_PATHS = {
  auth: {
    register: "/auth/register",
    login: "/auth/login",
    logout: "/auth/logout",
    refresh: "/auth/refresh",
    me: "/auth/me",
  },
  market: {
    prices: "/market/prices",
    instruments: "/market/instruments",
    status: "/market/status",
  },
  account: {
    account: "/account",
    balance: "/account/balance",
    ledger: "/account/ledger",
  },
  orders: {
    collection: "/orders",
  },
  positions: {
    collection: "/positions",
  },
  trades: {
    collection: "/trades",
  },
  plans: {
    collection: "/plans",
  },
  subscription: "/subscription",
  entitlements: "/entitlements",
  admin: {
    users: "/admin/users",
    events: "/admin/events",
    orders: "/admin/orders",
    positions: "/admin/positions",
    trades: "/admin/trades",
    tradeStats: "/admin/trades/stats",
    systemStatus: "/admin/system/status",
    systemErrors: "/admin/system/errors",
    featureFlags: "/admin/feature-flags",
    actions: "/admin/actions",
  },
} as const;

export function orderPath(orderId: string): string {
  return `${API_PATHS.orders.collection}/${encodeURIComponent(orderId)}`;
}

export function positionPath(positionId: string): string {
  return `${API_PATHS.positions.collection}/${encodeURIComponent(positionId)}`;
}

export function closePositionPath(positionId: string): string {
  return `${positionPath(positionId)}/close`;
}

export function adminUserPath(userId: string): string {
  return `${API_PATHS.admin.users}/${encodeURIComponent(userId)}`;
}

export function adminBlockUserPath(userId: string): string {
  return `${adminUserPath(userId)}/block`;
}

export function adminUnblockUserPath(userId: string): string {
  return `${adminUserPath(userId)}/unblock`;
}

export function adminFeatureFlagPath(key: string): string {
  return `${API_PATHS.admin.featureFlags}/${encodeURIComponent(key)}`;
}
