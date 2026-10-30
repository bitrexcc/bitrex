"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";
import { useCancelOrder, useOrders } from "@/features/orders/hooks";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { PanelSkeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { OrdersTable } from "@/components/trading/tables";
import type { Order } from "@/types/contract";

const WORKING = ["OPEN", "PARTIALLY_FILLED", "PENDING_TRIGGER"] as const;

export default function OrdersPage() {
  const [scope, setScope] = useState<"working" | "all">("working");
  const [cancelTarget, setCancelTarget] = useState<Order | null>(null);
  const orders = useOrders(scope === "working" ? { status: [...WORKING] } : {});
  const cancelOrder = useCancelOrder();

  async function handleCancel() {
    if (!cancelTarget) return;
    try {
      await cancelOrder.mutateAsync(cancelTarget.id);
      toast.success("Cancel request accepted by the API.");
      setCancelTarget(null);
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Cancel failed.");
    }
  }

  const rows = orders.data?.data ?? [];

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Trading"
        title="Orders"
        description="Orders are intents. Cancelling keeps the record and its fills; nothing is deleted."
        actions={
          <Button asChild size="sm">
            <Link href="/trade/BTCUSDT">New order</Link>
          </Button>
        }
      />

      <Panel>
        <PanelHeader
          title="Order list"
          description={
            scope === "working"
              ? "Open, partially filled and pending-trigger orders"
              : "All statuses, newest first"
          }
          actions={
            <Tabs value={scope} onValueChange={(value) => setScope(value as "working" | "all")}>
              <TabsList className="border-0">
                <TabsTrigger value="working">Working</TabsTrigger>
                <TabsTrigger value="all">All</TabsTrigger>
              </TabsList>
            </Tabs>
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
            <PanelSkeleton rows={6} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title={scope === "working" ? "No working orders" : "No orders yet"}
            description={
              scope === "working"
                ? "Open, partially filled and pending-trigger orders will appear here."
                : "Submitted orders appear here with their server-assigned status."
            }
            appliedFilters={
              scope === "working" ? ["status=OPEN,PARTIALLY_FILLED,PENDING_TRIGGER"] : []
            }
            onResetFilters={scope === "all" ? undefined : () => setScope("all")}
          />
        ) : (
          <OrdersTable
            orders={rows}
            onCancel={(order) => setCancelTarget(order)}
            pendingId={cancelOrder.isPending ? cancelTarget?.id : null}
          />
        )}
      </Panel>

      <p className="px-1 text-[0.6875rem] text-faint">
        The contract has no partial close or amend endpoint; modifying an order means cancelling and
        submitting a new one. Protective orders attached to a fill are listed as their own orders.
      </p>

      <Dialog open={cancelTarget !== null} onOpenChange={(open) => !open && setCancelTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Cancel {cancelTarget?.symbol} order?</DialogTitle>
            <DialogDescription>
              The order becomes CANCELED and any remaining reserved margin is released by the
              backend. Fills already executed remain in history.
            </DialogDescription>
          </DialogHeader>
          <dl className="mt-4 grid grid-cols-2 gap-2 rounded border border-line bg-canvas p-2 text-xs">
            <div>
              <dt className="text-faint">Type</dt>
              <dd>{cancelTarget?.type}</dd>
            </div>
            <div>
              <dt className="text-faint">Status</dt>
              <dd>
                <Badge tone="warning">{cancelTarget?.status ?? "—"}</Badge>
              </dd>
            </div>
          </dl>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setCancelTarget(null)}>
              Keep order
            </Button>
            <Button
              variant="danger"
              onClick={() => void handleCancel()}
              disabled={cancelOrder.isPending}
            >
              {cancelOrder.isPending ? "Cancelling…" : "Cancel order"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
