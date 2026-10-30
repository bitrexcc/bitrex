"use client";

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";

export function usePlans() {
  return useQuery({ queryKey: ["plans"], queryFn: () => api.plans.list(), staleTime: 5 * 60_000 });
}

export function useSubscription() {
  return useQuery({ queryKey: ["subscription"], queryFn: () => api.plans.subscription() });
}

export function useEntitlements() {
  return useQuery({ queryKey: ["entitlements"], queryFn: () => api.plans.entitlements() });
}
