"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";

export function useAccount() {
  return useQuery({
    queryKey: ["account", "profile"],
    queryFn: () => api.account.get(),
    staleTime: 60_000,
  });
}

export function useBalance() {
  return useQuery({
    queryKey: ["account", "balance"],
    queryFn: () => api.account.balance(),
    refetchInterval: 15_000,
  });
}

export function useLedger(entryType?: string) {
  return useInfiniteQuery({
    queryKey: ["account", "ledger", entryType ?? "all"],
    queryFn: ({ pageParam }) =>
      api.account.ledger({
        limit: 20,
        cursor: pageParam,
        entryType: entryType ? [entryType as never] : undefined,
      }),
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (lastPage) => lastPage.pagination.nextCursor ?? undefined,
  });
}
