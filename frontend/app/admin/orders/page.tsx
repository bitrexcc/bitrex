"use client";

import { useDeferredValue, useState } from "react";

import { flattenPages, useAdminOrders } from "@/features/admin/hooks";
import { useInitialSearchParam } from "@/lib/hooks/use-initial-search-param";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Select } from "@/components/ui/select";
import { PanelSkeleton } from "@/components/ui/skeleton";
import { OrdersTable } from "@/components/trading/tables";
import { titleCase } from "@/lib/utils";
import type { OrderStatus } from "@/types/contract";

const STATUS_OPTIONS = [
  { value: "all", label: "All statuses" },
  { value: "OPEN", label: "Open" },
  { value: "PARTIALLY_FILLED", label: "Partially filled" },
  { value: "PENDING_TRIGGER", label: "Pending trigger" },
  { value: "FILLED", label: "Filled" },
  { value: "CANCELED", label: "Canceled" },
  { value: "REJECTED", label: "Rejected" },
  { value: "EXPIRED", label: "Expired" },
];

export default function AdminOrdersPage() {
  const initialUser = useInitialSearchParam("userId");
  const [userId, setUserId] = useState(initialUser);
  const [status, setStatus] = useState("all");
  const deferredUserId = useDeferredValue(userId.trim());

  const orders = useAdminOrders({
    userId: deferredUserId || undefined,
    status: status === "all" ? undefined : [status as OrderStatus],
  });
  const rows = flattenPages(orders.data);

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Administration"
        title="Orders"
        description="Cross-user orders, read-only. Admins cannot cancel or modify user orders in this contract."
      />

      <Panel>
        <PanelHeader
          title="All orders"
          description="Newest first by createdAt."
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
                aria-label="Filter by status"
                value={status}
                onValueChange={setStatus}
                options={STATUS_OPTIONS}
                className="w-40"
              />
            </div>
          }
        />

        {orders.isError ? (
          <ErrorState
            error={orders.error}
            title="Orders unavailable"
            onRetry={() => void orders.refetch()}
          />
        ) : orders.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={8} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No orders match these filters"
            description="Cross-user order data is served only by the documented admin endpoint."
            appliedFilters={[
              ...(deferredUserId ? [`userId=${deferredUserId}`] : []),
              ...(status === "all" ? [] : [`status=${titleCase(status)}`]),
            ]}
            onResetFilters={() => {
              setUserId("");
              setStatus("all");
            }}
          />
        ) : (
          <>
            <OrdersTable orders={rows} showUser />
            <div className="flex items-center justify-between border-t border-line px-4 py-2">
              <p className="text-[0.6875rem] text-faint">{rows.length} orders loaded</p>
              {orders.hasNextPage ? (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={orders.isFetchingNextPage}
                  onClick={() => void orders.fetchNextPage()}
                >
                  {orders.isFetchingNextPage ? "Loading…" : "Load more"}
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
