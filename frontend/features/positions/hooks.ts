"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { PositionQuery } from "@/lib/api/contract";
import { generateIdempotencyKey } from "@/lib/utils";

export function usePositions(query: PositionQuery = {}) {
  return useQuery({
    queryKey: ["positions", query],
    queryFn: () => api.positions.list({ limit: 50, status: ["OPEN"], ...query }),
    refetchInterval: 15_000,
  });
}

export function useClosePosition() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: { positionId: string; reason: string | null }) =>
      api.positions.close(input.positionId, { reason: input.reason }, generateIdempotencyKey()),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["positions"] });
      void queryClient.invalidateQueries({ queryKey: ["orders"] });
      void queryClient.invalidateQueries({ queryKey: ["trades"] });
      void queryClient.invalidateQueries({ queryKey: ["account"] });
    },
  });
}
