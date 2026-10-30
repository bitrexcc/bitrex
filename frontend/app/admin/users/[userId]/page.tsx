"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ArrowLeft, Ban, Undo2 } from "lucide-react";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";
import { useAdminUser, useBlockUser, useUnblockUser } from "@/features/admin/hooks";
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
import { OrdersTable, PositionsTable } from "@/components/trading/tables";
import { formatDecimal, formatSigned, formatTimestamp } from "@/lib/utils";

export default function AdminUserDetailPage() {
  const params = useParams<{ userId: string }>();
  const userId = params?.userId ?? "";
  const user = useAdminUser(userId);
  const blockUser = useBlockUser();
  const unblockUser = useUnblockUser();

  const [dialog, setDialog] = useState<"block" | "unblock" | null>(null);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState<string | null>(null);

  const data = user.data;
  const isBlocked = data?.status === "BLOCKED";

  async function submit() {
    const trimmed = reason.trim();
    if (trimmed.length < 4 || trimmed.length > 500) {
      setReasonError("Give a reason between 4 and 500 characters.");
      return;
    }
    try {
      if (dialog === "block") {
        await blockUser.mutateAsync({ userId, reason: trimmed });
        toast.success("User blocked. Sessions were revoked by the backend.");
      } else {
        await unblockUser.mutateAsync({ userId, reason: trimmed });
        toast.success("User unblocked. Sessions are not resurrected.");
      }
      setDialog(null);
      setReason("");
      setReasonError(null);
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "The action failed.");
    }
  }

  if (user.isPending) {
    return (
      <div className="space-y-3 p-4">
        <PanelSkeleton rows={4} />
        <PanelSkeleton rows={5} />
      </div>
    );
  }

  if (user.isError) {
    return (
      <div className="p-4">
        <ErrorState
          error={user.error}
          title="User could not be loaded"
          onRetry={() => void user.refetch()}
        />
      </div>
    );
  }

  if (!data) {
    return (
      <div className="p-4">
        <EmptyState title="User not found" description="The API returned no user for this id." />
      </div>
    );
  }

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="User detail"
        title={data.displayName}
        description={data.email}
        actions={
          <>
            <Button asChild size="sm" variant="ghost">
              <Link href="/admin/users">
                <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> All users
              </Link>
            </Button>
            {isBlocked ? (
              <Button size="sm" variant="secondary" onClick={() => setDialog("unblock")}>
                <Undo2 className="h-3.5 w-3.5" aria-hidden /> Unblock user
              </Button>
            ) : (
              <Button size="sm" variant="danger" onClick={() => setDialog("block")}>
                <Ban className="h-3.5 w-3.5" aria-hidden /> Block user
              </Button>
            )}
          </>
        }
      />

      <div className="grid gap-3 lg:grid-cols-3">
        <Panel className="lg:col-span-2">
          <PanelHeader title="Identity" />
          <dl className="grid grid-cols-2 gap-3 p-4 text-xs">
            {[
              ["User id", data.id],
              ["Email", data.email],
              ["Status", data.status],
              ["Roles", data.roles.join(" · ")],
              ["Registered", formatTimestamp(data.createdAt)],
              ["Last activity", formatTimestamp(data.lastActivityAt)],
              ["Blocked at", data.blockedAt ? formatTimestamp(data.blockedAt) : "—"],
              ["Blocked reason", data.blockedReason ?? "—"],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-faint">{label}</dt>
                <dd className="mt-0.5 break-all text-foreground">
                  {label === "Status" ? (
                    <Badge tone={statusTone(data.status)}>{data.status}</Badge>
                  ) : (
                    value
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </Panel>

        <Panel>
          <PanelHeader title="Balance snapshot" description="Server-derived, not stored" />
          <div className="space-y-2 p-4 text-xs">
            {data.balance ? (
              <>
                <div className="flex justify-between">
                  <span className="text-faint">Collateral</span>
                  <span className="numeric">{formatDecimal(data.balance.collateralBalance)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-faint">Reserved margin</span>
                  <span className="numeric">{formatDecimal(data.balance.reservedMargin)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-faint">Unrealized PnL</span>
                  <span className="numeric">{formatSigned(data.balance.unrealizedPnl)}</span>
                </div>
                <div className="flex justify-between border-t border-line pt-2">
                  <span className="text-faint">Equity</span>
                  <span className="numeric text-foreground">
                    {formatDecimal(data.balance.equity)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-faint">Free margin</span>
                  <span className="numeric">{formatDecimal(data.balance.freeMargin)}</span>
                </div>
                <p className="pt-2 text-[0.625rem] text-faint">
                  asOf {formatTimestamp(data.balance.asOf)} · {data.balance.priceSource} prices
                </p>
              </>
            ) : (
              <p className="text-muted">No virtual account exists for this user.</p>
            )}
          </div>
        </Panel>
      </div>

      <Panel>
        <PanelHeader
          title="Open positions"
          description={`${data.openPositionCount} reported · list capped by the API`}
        />
        {data.positions.length === 0 ? (
          <EmptyState title="No open positions" />
        ) : (
          <PositionsTable positions={data.positions} showUser={false} />
        )}
      </Panel>

      <Panel>
        <PanelHeader
          title="Recent orders"
          description={`${data.openOrderCount} open · recent list is partial`}
        />
        {data.recentOrders.length === 0 ? (
          <EmptyState title="No recent orders" />
        ) : (
          <OrdersTable orders={data.recentOrders} />
        )}
      </Panel>

      <div className="flex flex-wrap gap-2 px-1 text-[0.6875rem]">
        <Link className="text-muted hover:text-foreground" href={`/admin/orders?userId=${data.id}`}>
          All orders →
        </Link>
        <Link
          className="text-muted hover:text-foreground"
          href={`/admin/positions?userId=${data.id}`}
        >
          All positions →
        </Link>
        <Link className="text-muted hover:text-foreground" href={`/admin/trades?userId=${data.id}`}>
          Executions →
        </Link>
        <Link className="text-muted hover:text-foreground" href={`/admin/events?userId=${data.id}`}>
          Events →
        </Link>
        <Link
          className="text-muted hover:text-foreground"
          href={`/admin/audit?targetId=${data.id}`}
        >
          Audit →
        </Link>
      </div>

      <Dialog open={dialog !== null} onOpenChange={(open) => !open && setDialog(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {dialog === "block" ? "Block this user?" : "Unblock this user?"}
            </DialogTitle>
            <DialogDescription>
              {dialog === "block"
                ? `${data.email}: active sessions end immediately; sign-in and trading are prevented. Balances, positions, ledger history and subscription are unchanged. Reversible via Unblock.`
                : `${data.email}: sign-in and trading are restored. Existing sessions are not resurrected — the user must sign in again.`}
            </DialogDescription>
          </DialogHeader>

          <div className="mt-4 space-y-2">
            <Field
              label="Reason (required)"
              htmlFor="admin-reason"
              error={reasonError}
              hint="4–500 characters, recorded in the audit trail with this action."
            >
              <Input
                id="admin-reason"
                value={reason}
                maxLength={500}
                onChange={(event) => {
                  setReason(event.target.value);
                  setReasonError(null);
                }}
                placeholder={dialog === "block" ? "Reason for blocking" : "Reason for unblocking"}
              />
            </Field>
            <p className="text-[0.625rem] text-faint">
              An idempotency key is generated for this confirmation. The result is written to{" "}
              <code className="font-mono">admin_actions</code>.
            </p>
          </div>

          <DialogFooter>
            <Button variant="ghost" onClick={() => setDialog(null)}>
              Cancel
            </Button>
            <Button
              variant={dialog === "block" ? "danger" : "primary"}
              onClick={() => void submit()}
              disabled={blockUser.isPending || unblockUser.isPending}
            >
              {blockUser.isPending || unblockUser.isPending
                ? "Submitting…"
                : dialog === "block"
                  ? "Block user"
                  : "Unblock user"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
