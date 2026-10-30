"use client";

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";

export function useInstruments(q?: string) {
  return useQuery({
    queryKey: ["market", "instruments", q ?? "all"],
    queryFn: () => api.market.instruments({ limit: 200, status: ["ACTIVE"], q }),
    staleTime: 5 * 60_000,
  });
}

/**
 * Quotes are polled because `docs/API.md` defines no streaming endpoint (ADR-0021 is still open).
 * The interface never claims a live socket it does not have.
 */
export function usePrices() {
  return useQuery({
    queryKey: ["market", "prices"],
    queryFn: () => api.market.prices(),
    refetchInterval: 15_000,
  });
}

export function useMarketStatus() {
  return useQuery({
    queryKey: ["market", "status"],
    queryFn: () => api.market.status(),
    refetchInterval: 30_000,
  });
}

export function useDemoMarketStats(symbol: string) {
  return useQuery({
    queryKey: ["demo", "stats", symbol],
    queryFn: async () => (api.demo ? api.demo.stats(symbol) : null),
    enabled: Boolean(api.demo) && symbol.length > 0,
    staleTime: 60_000,
  });
}

export function useDemoCandles(symbol: string, timeframe: string) {
  return useQuery({
    queryKey: ["demo", "candles", symbol, timeframe],
    queryFn: async () => (api.demo ? api.demo.candles({ symbol, timeframe }) : []),
    enabled: Boolean(api.demo) && symbol.length > 0,
    staleTime: 30_000,
  });
}

export function useDemoOrderBook(symbol: string) {
  return useQuery({
    queryKey: ["demo", "orderbook", symbol],
    queryFn: async () => (api.demo ? api.demo.orderBook(symbol) : null),
    enabled: Boolean(api.demo) && symbol.length > 0,
    refetchInterval: 10_000,
  });
}
