"use client";

import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type InfiniteData,
} from "@tanstack/react-query";

import { api } from "@/lib/api";
import type {
  AdminActionsQuery,
  AdminErrorsQuery,
  AdminEventsQuery,
  AdminOrdersQuery,
  AdminPositionsQuery,
  AdminTradesQuery,
  AdminUsersQuery,
  TradeStatsQuery,
} from "@/lib/api/contract";
import { generateIdempotencyKey } from "@/lib/utils";
import type { Paginated } from "@/types/api";
import type {
  AdminAction,
  AdminFill,
  AdminOrder,
  AdminPosition,
  AdminUserSummary,
  ErrorRecord,
  EventRecord,
} from "@/types/contract";

export type Filter<T> = Omit<T, "limit" | "cursor">;

function usePaginated<T>(
  key: readonly unknown[],
  fetchPage: (cursor?: string) => Promise<Paginated<T>>,
) {
  return useInfiniteQuery({
    queryKey: key,
    queryFn: ({ pageParam }) => fetchPage(pageParam),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.pagination.nextCursor ?? undefined,
  });
}

export function flattenPages<T>(data: InfiniteData<Paginated<T>> | undefined): T[] {
  return data?.pages.flatMap((page) => page.data) ?? [];
}

export function useAdminUsers(filters: Filter<AdminUsersQuery>) {
  return usePaginated<AdminUserSummary>(["admin", "users", filters], (cursor) =>
    api.admin.users({ ...filters, limit: 50, cursor }),
  );
}

export function useAdminUser(userId: string) {
  return useQuery({
    queryKey: ["admin", "user", userId],
    queryFn: () => api.admin.user(userId),
    enabled: userId.length > 0,
  });
}

export function useAdminEvents(filters: Filter<AdminEventsQuery>) {
  return usePaginated<EventRecord>(["admin", "events", filters], (cursor) =>
    api.admin.events({ ...filters, limit: 50, cursor }),
  );
}

export function useAdminOrders(filters: Filter<AdminOrdersQuery>) {
  return usePaginated<AdminOrder>(["admin", "orders", filters], (cursor) =>
    api.admin.orders({ ...filters, limit: 50, cursor }),
  );
}

export function useAdminPositions(filters: Filter<AdminPositionsQuery>) {
  return usePaginated<AdminPosition>(["admin", "positions", filters], (cursor) =>
    api.admin.positions({ ...filters, limit: 50, cursor }),
  );
}

export function useAdminTrades(filters: Filter<AdminTradesQuery>) {
  return usePaginated<AdminFill>(["admin", "trades", filters], (cursor) =>
    api.admin.trades({ ...filters, limit: 50, cursor }),
  );
}

export function useAdminTradeStats(query: TradeStatsQuery) {
  return useQuery({
    queryKey: ["admin", "trade-stats", query],
    queryFn: () => api.admin.tradeStats(query),
  });
}

export function useAdminSystemStatus() {
  return useQuery({
    queryKey: ["admin", "system-status"],
    queryFn: () => api.admin.systemStatus(),
    refetchInterval: 30_000,
  });
}

export function useAdminErrors(filters: Filter<AdminErrorsQuery>) {
  return usePaginated<ErrorRecord>(["admin", "errors", filters], (cursor) =>
    api.admin.systemErrors({ ...filters, limit: 50, cursor }),
  );
}

export function useAdminFeatureFlags() {
  return useQuery({
    queryKey: ["admin", "feature-flags"],
    queryFn: () => api.admin.featureFlags(),
  });
}

export function useAdminActions(filters: Filter<AdminActionsQuery>) {
  return usePaginated<AdminAction>(["admin", "actions", filters], (cursor) =>
    api.admin.actions({ ...filters, limit: 50, cursor }),
  );
}

export function useBlockUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { userId: string; reason: string }) =>
      api.admin.blockUser(input.userId, { reason: input.reason }, generateIdempotencyKey()),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "user", updated.id] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "actions"] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "events"] });
    },
  });
}

export function useUnblockUser() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { userId: string; reason: string }) =>
      api.admin.unblockUser(input.userId, { reason: input.reason }, generateIdempotencyKey()),
    onSuccess: (updated) => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "user", updated.id] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "actions"] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "events"] });
    },
  });
}

export function useUpdateFeatureFlag() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { key: string; enabled: boolean; reason: string }) =>
      api.admin.updateFeatureFlag(
        input.key,
        { enabled: input.enabled, reason: input.reason },
        generateIdempotencyKey(),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "feature-flags"] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "actions"] });
    },
  });
}
