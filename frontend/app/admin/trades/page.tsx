"use client";

import { useDeferredValue, useState } from "react";

import { flattenPages, useAdminTradeStats, useAdminTrades } from "@/features/admin/hooks";
import { useInitialSearchParam } from "@/lib/hooks/use-initial-search-param";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { PanelSkeleton } from "@/components/ui/skeleton";
import { Stat } from "@/components/ui/stat";
import { FillsTable } from "@/components/trading/tables";
import { formatDecimal, formatTimestamp } from "@/lib/utils";

export default function AdminTradesPage() {
  const initialUser = useInitialSearchParam("userId");
  const [userId, setUserId] = useState(initialUser);
  const [orderId, setOrderId] = useState("");
  const deferredUserId = useDeferredValue(userId.trim());
  const deferredOrderId = useDeferredValue(orderId.trim());

  const stats = useAdminTradeStats({});
  const trades = useAdminTrades({
    userId: deferredUserId || undefined,
    orderId: deferredOrderId || undefined,
  });
  const rows = flattenPages(trades.data);

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Administration"
        title="Trades and statistics"
        description="Executions are immutable. Aggregates are served by /api/admin/trades/stats and always state their window and definition."
      />

      {stats.isError ? (
        <ErrorState compact error={stats.error} onRetry={() => void stats.refetch()} />
      ) : stats.isPending ? (
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="rounded-panel border border-line bg-surface p-4">
              <PanelSkeleton rows={1} />
            </div>
          ))}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
            <Stat
              label="Total volume"
              value={formatDecimal(stats.data?.totalVolume, { maxFractionDigits: 2 })}
              hint="Σ notional of fills in the window"
            />
            <Stat
              label="Fills"
              value={stats.data?.totalFills.toLocaleString("en-US") ?? "—"}
              hint="Count in the window"
            />
            <Stat
              label="Fees"
              value={formatDecimal(stats.data?.totalFees, { maxFractionDigits: 2 })}
              hint="Σ fee of fills in the window"
            />
            <Stat
              label="Active users"
              value={stats.data?.activeUsers.toLocaleString("en-US") ?? "—"}
              hint="Distinct users with ≥ 1 fill"
            />
          </div>
          <p className="px-1 text-[0.6875rem] text-faint">
            Window {formatTimestamp(stats.data?.window.from)} →{" "}
            {formatTimestamp(stats.data?.window.to)} · open positions{" "}
            {stats.data?.openPositions ?? "—"} (point-in-time) · open orders{" "}
            {stats.data?.openOrderCount ?? "—"} (point-in-time).
          </p>
        </>
      )}

      <Panel>
        <PanelHeader
          title="Executions"
          description="Newest first by executedAt, then id."
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Input
                value={userId}
                onChange={(event) => setUserId(event.target.value)}
                placeholder="User id"
                aria-label="Filter by user id"
                className="h-8 w-52 text-xs"
              />
              <Input
                value={orderId}
                onChange={(event) => setOrderId(event.target.value)}
                placeholder="Order id"
                aria-label="Filter by order id"
                className="h-8 w-52 text-xs"
              />
            </div>
          }
        />

        {trades.isError ? (
          <ErrorState
            error={trades.error}
            title="Executions unavailable"
            onRetry={() => void trades.refetch()}
          />
        ) : trades.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={8} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No executions match these filters"
            description="Fills are never edited or deleted; corrections arrive as new ledger transactions."
            appliedFilters={[
              ...(deferredUserId ? [`userId=${deferredUserId}`] : []),
              ...(deferredOrderId ? [`orderId=${deferredOrderId}`] : []),
            ]}
            onResetFilters={() => {
              setUserId("");
              setOrderId("");
            }}
          />
        ) : (
          <>
            <FillsTable fills={rows} showUser />
            <div className="flex items-center justify-between border-t border-line px-4 py-2">
              <p className="text-[0.6875rem] text-faint">{rows.length} executions loaded</p>
              {trades.hasNextPage ? (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={trades.isFetchingNextPage}
                  onClick={() => void trades.fetchNextPage()}
                >
                  {trades.isFetchingNextPage ? "Loading…" : "Load more"}
                </Button>
              ) : (
                <span className="text-[0.6875rem] text-faint">End of results</span>
              )}
            </div>
          </>
        )}
      </Panel>
    </div>
  );
}
