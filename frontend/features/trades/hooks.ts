"use client";

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { TradeQuery } from "@/lib/api/contract";

export function useTrades(query: TradeQuery = {}) {
  return useQuery({
    queryKey: ["trades", query],
    queryFn: () => api.trades.list({ limit: 100, ...query }),
    refetchInterval: 30_000,
  });
}
