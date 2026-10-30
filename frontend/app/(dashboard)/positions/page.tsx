"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";
import { useClosePosition, usePositions } from "@/features/positions/hooks";
import { Badge, statusTone } from "@/components/ui/badge";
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
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { PanelSkeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PositionsTable } from "@/components/trading/tables";
import { formatDecimal, formatSigned } from "@/lib/utils";
import type { Position } from "@/types/contract";

export default function PositionsPage() {
  const [status, setStatus] = useState<"OPEN" | "CLOSED">("OPEN");
  const [closeTarget, setCloseTarget] = useState<Position | null>(null);
  const [reason, setReason] = useState("");
  const positions = usePositions({ status: [status] });
  const closePosition = useClosePosition();

  async function handleClose() {
    if (!closeTarget) return;
    try {
      await closePosition.mutateAsync({
        positionId: closeTarget.id,
        reason: reason.trim() ? reason.trim() : null,
      });
      toast.success("Close submitted. PnL and ledger entries are written by the backend.");
      setCloseTarget(null);
      setReason("");
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Close failed.");
    }
  }

  const rows = positions.data?.data ?? [];

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Exposure"
        title="Positions"
        description="Net exposure per instrument. Mark price, liquidation price and PnL are server values."
        actions={
          <Button asChild size="sm" variant="secondary">
            <Link href="/trade/BTCUSDT">Open terminal</Link>
          </Button>
        }
      />

      <Panel>
        <PanelHeader
          title="Position list"
          description="Liquidation is a system action and is never user-triggerable."
          actions={
            <Tabs value={status} onValueChange={(value) => setStatus(value as "OPEN" | "CLOSED")}>
              <TabsList className="border-0">
                <TabsTrigger value="OPEN">Open</TabsTrigger>
                <TabsTrigger value="CLOSED">Closed</TabsTrigger>
              </TabsList>
            </Tabs>
          }
        />

        {positions.isError ? (
          <ErrorState
            error={positions.error}
            title="Positions unavailable"
            description="Positions cannot be marked without market data; no values are substituted."
            onRetry={() => void positions.refetch()}
          />
        ) : positions.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={5} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title={status === "OPEN" ? "No open positions" : "No closed positions"}
            description={
              status === "OPEN"
                ? "Open a position from the trading terminal. Exposure appears here after the backend confirms it."
                : "Closed positions remain retrievable for history."
            }
            appliedFilters={[`status=${status}`]}
            onResetFilters={() => setStatus(status === "OPEN" ? "CLOSED" : "OPEN")}
          />
        ) : (
          <PositionsTable
            positions={rows}
            onClose={status === "OPEN" ? (position) => setCloseTarget(position) : undefined}
            pendingId={closePosition.isPending ? closeTarget?.id : null}
            emptyMessage="No positions."
          />
        )}
      </Panel>

      <Dialog open={closeTarget !== null} onOpenChange={(open) => !open && setCloseTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Close position?</DialogTitle>
            <DialogDescription>
              A full market close is submitted with an idempotency key. The backend realizes PnL,
              releases margin, cancels protective orders and appends ledger entries.
            </DialogDescription>
          </DialogHeader>

          <dl className="mt-4 grid grid-cols-2 gap-2 rounded border border-line bg-canvas p-3 text-xs">
            <div>
              <dt className="text-faint">Instrument</dt>
              <dd className="text-foreground">{closeTarget?.symbol}</dd>
            </div>
            <div>
              <dt className="text-faint">Side</dt>
              <dd>
                <Badge tone={closeTarget?.side === "LONG" ? "positive" : "negative"}>
                  {closeTarget?.side}
                </Badge>
              </dd>
            </div>
            <div>
              <dt className="text-faint">Quantity</dt>
              <dd className="numeric">
                {formatDecimal(closeTarget?.quantity, { maxFractionDigits: 4 })}
              </dd>
            </div>
            <div>
              <dt className="text-faint">Unrealized PnL</dt>
              <dd className="numeric">{formatSigned(closeTarget?.unrealizedPnl)}</dd>
            </div>
            <div>
              <dt className="text-faint">Status</dt>
              <dd>
                <Badge tone={statusTone(closeTarget?.status ?? "")}>{closeTarget?.status}</Badge>
              </dd>
            </div>
            <div>
              <dt className="text-faint">Reversible?</dt>
              <dd className="text-muted">No — a new position must be opened</dd>
            </div>
          </dl>

          <div className="mt-4">
            <Field
              label="Reason (optional)"
              htmlFor="position-close-reason"
              hint="At most 140 characters"
            >
              <Input
                id="position-close-reason"
                value={reason}
                maxLength={140}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Manual close"
              />
            </Field>
          </div>

          <DialogFooter>
            <Button variant="ghost" onClick={() => setCloseTarget(null)}>
              Keep position
            </Button>
            <Button
              variant="danger"
              onClick={() => void handleClose()}
              disabled={closePosition.isPending}
            >
              {closePosition.isPending ? "Closing…" : "Close position"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
