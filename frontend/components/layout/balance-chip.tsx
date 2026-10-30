"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { formatAmount } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip } from "@/components/ui/tooltip";

export function BalanceChip() {
  const { data, isPending, isError } = useQuery({
    queryKey: ["account", "balance", "chip"],
    queryFn: () => api.account.balance(),
  });

  return (
    <Tooltip
      label={
        data
          ? `Equity snapshot from the server. Free margin ${formatAmount(data.freeMargin, data.settlementAsset)}.`
          : "Virtual balance snapshot from the API"
      }
    >
      <Link
        href="/assets"
        className="hidden items-center gap-2 rounded-md border border-line bg-raised px-2.5 py-1.5 text-xs md:flex"
      >
        <span className="text-faint">Equity</span>
        {isPending ? (
          <Skeleton className="h-4 w-24" />
        ) : isError ? (
          <span className="text-negative">unavailable</span>
        ) : (
          <span className="numeric text-foreground">
            {formatAmount(data?.equity ?? null, data?.settlementAsset ?? "USDT", {
              maxFractionDigits: 2,
            })}
          </span>
        )}
      </Link>
    </Tooltip>
  );
}
