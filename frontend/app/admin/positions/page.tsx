"use client";

import { useDeferredValue, useState } from "react";

import { flattenPages, useAdminPositions } from "@/features/admin/hooks";
import { useInitialSearchParam } from "@/lib/hooks/use-initial-search-param";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Select } from "@/components/ui/select";
import { PanelSkeleton } from "@/components/ui/skeleton";
import { PositionsTable } from "@/components/trading/tables";
import type { PositionStatus } from "@/types/contract";

const STATUS_OPTIONS = [
  { value: "OPEN", label: "Open" },
  { value: "CLOSED", label: "Closed" },
  { value: "LIQUIDATING", label: "Liquidating" },
  { value: "LIQUIDATED", label: "Liquidated" },
];

export default function AdminPositionsPage() {
  const initialUser = useInitialSearchParam("userId");
  const [userId, setUserId] = useState(initialUser);
  const [status, setStatus] = useState("OPEN");
  const deferredUserId = useDeferredValue(userId.trim());

  const positions = useAdminPositions({
    userId: deferredUserId || undefined,
    status: [status as PositionStatus],
  });
  const rows = flattenPages(positions.data);

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Administration"
        title="Positions"
        description="Cross-user exposure, read-only. Mark price and unrealized PnL are point-in-time server values; liquidation prices are never recomputed here."
      />

      <Panel>
        <PanelHeader
          title="Positions by status"
          description="Sorted by updatedAt, newest first."
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Input
                value={userId}
                onChange={(event) => setUserId(event.target.value)}
                placeholder="User id"
                aria-label="Filter by user id"
                className="h-8 w-56 text-xs"
              />
              <Select
                aria-label="Filter by position status"
                value={status}
                onValueChange={setStatus}
                options={STATUS_OPTIONS}
                className="w-36"
              />
            </div>
          }
        />

        {positions.isError ? (
          <ErrorState
            error={positions.error}
            title="Positions unavailable"
            description="The endpoint returns 503 when market data is stale; no substitute values are shown."
            onRetry={() => void positions.refetch()}
          />
        ) : positions.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={6} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No positions match this filter"
            description="An empty result is rendered as empty, not as zero exposure."
            appliedFilters={[
              `status=${status}`,
              ...(deferredUserId ? [`userId=${deferredUserId}`] : []),
            ]}
            onResetFilters={() => {
              setUserId("");
              setStatus("OPEN");
            }}
          />
        ) : (
          <>
            <PositionsTable positions={rows} showUser emptyMessage="No positions." />
            <div className="flex items-center justify-between border-t border-line px-4 py-2">
              <p className="text-[0.6875rem] text-faint">{rows.length} positions loaded</p>
              {positions.hasNextPage ? (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={positions.isFetchingNextPage}
                  onClick={() => void positions.fetchNextPage()}
                >
                  {positions.isFetchingNextPage ? "Loading…" : "Load more"}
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
