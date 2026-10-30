"use client";

import { useState } from "react";
import { Flag } from "lucide-react";
import { toast } from "sonner";

import { ApiError } from "@/lib/api/errors";
import { useAdminFeatureFlags, useUpdateFeatureFlag } from "@/features/admin/hooks";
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
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { PanelSkeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatTimestamp } from "@/lib/utils";
import type { FeatureFlag } from "@/types/contract";

export default function AdminFeatureFlagsPage() {
  const flags = useAdminFeatureFlags();
  const updateFlag = useUpdateFeatureFlag();
  const [target, setTarget] = useState<FeatureFlag | null>(null);
  const [nextValue, setNextValue] = useState(false);
  const [reason, setReason] = useState("");
  const [reasonError, setReasonError] = useState<string | null>(null);

  function openDialog(flag: FeatureFlag, enabled: boolean) {
    setTarget(flag);
    setNextValue(enabled);
    setReason("");
    setReasonError(null);
  }

  async function submit() {
    if (!target) return;
    const trimmed = reason.trim();
    if (trimmed.length < 4 || trimmed.length > 500) {
      setReasonError("Give a reason between 4 and 500 characters.");
      return;
    }
    try {
      await updateFlag.mutateAsync({ key: target.key, enabled: nextValue, reason: trimmed });
      toast.success(`Flag ${target.key} updated and audited.`);
      setTarget(null);
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "The flag could not be updated.");
    }
  }

  const rows = flags.data?.data ?? [];

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Administration"
        title="Feature flags"
        description="Database-backed flags, distinct from subscription entitlements and account status. A missing row falls back to defaultEnabled."
      />

      <Panel>
        <PanelHeader
          title="Flag inventory"
          description="Every change requires a reason, an idempotency key, and writes an audit row."
        />

        {flags.isError ? (
          <ErrorState
            error={flags.error}
            title="Flags unavailable"
            onRetry={() => void flags.refetch()}
          />
        ) : flags.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={6} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<Flag className="h-6 w-6" aria-hidden />}
            title="No feature flags"
            description="The API returned an empty flag inventory."
          />
        ) : (
          <Table caption="Feature flags">
            <TableHeader>
              <TableRow>
                <TableHead>Key</TableHead>
                <TableHead>Description</TableHead>
                <TableHead>Effective</TableHead>
                <TableHead>Default</TableHead>
                <TableHead>Updated</TableHead>
                <TableHead>Updated by</TableHead>
                <TableHead className="text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((flag) => (
                <TableRow key={flag.key}>
                  <TableCell className="font-mono text-xs text-foreground">{flag.key}</TableCell>
                  <TableCell className="max-w-[22rem] text-xs text-muted">
                    {flag.description}
                  </TableCell>
                  <TableCell>
                    <Badge tone={flag.enabled ? "positive" : "negative"}>
                      {flag.enabled ? "Enabled" : "Disabled"}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <Badge tone="neutral">{flag.defaultEnabled ? "enabled" : "disabled"}</Badge>
                  </TableCell>
                  <TableCell className="text-xs text-muted">
                    {formatTimestamp(flag.updatedAt)}
                  </TableCell>
                  <TableCell className="font-mono text-[0.6875rem] text-muted">
                    {flag.updatedBy ? `${flag.updatedBy.slice(0, 8)}…` : "never"}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      size="sm"
                      variant={flag.enabled ? "danger" : "secondary"}
                      onClick={() => openDialog(flag, !flag.enabled)}
                    >
                      {flag.enabled ? "Disable" : "Enable"}
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Panel>

      <Dialog open={target !== null} onOpenChange={(open) => !open && setTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {nextValue ? "Enable" : "Disable"}{" "}
              <span className="font-mono text-sm">{target?.key}</span>?
            </DialogTitle>
            <DialogDescription>
              This affects all users&apos; availability of this capability and takes effect on the
              next evaluation. It is recorded in the audit trail with your actor id, the previous
              value{" "}
              <span className="text-foreground">{target?.enabled ? "enabled" : "disabled"}</span>,
              the new value{" "}
              <span className="text-foreground">{nextValue ? "enabled" : "disabled"}</span>, and the
              reason below.
            </DialogDescription>
          </DialogHeader>

          <div className="mt-4 space-y-3">
            <Switch
              id="flag-next"
              checked={nextValue}
              onCheckedChange={setNextValue}
              label="New effective value"
              description={nextValue ? "Flag will be enabled" : "Flag will be disabled"}
            />
            <Field
              label="Reason (required)"
              htmlFor="flag-reason"
              error={reasonError}
              hint="4–500 characters. Stored in admin_actions, not in the flag row."
            >
              <Input
                id="flag-reason"
                value={reason}
                maxLength={500}
                onChange={(event) => {
                  setReason(event.target.value);
                  setReasonError(null);
                }}
                placeholder="Why is this changing?"
              />
            </Field>
            <p className="text-[0.625rem] text-faint">
              Toggling a flag does not grant a plan, and blocking a user does not change a flag.
            </p>
          </div>

          <DialogFooter>
            <Button variant="ghost" onClick={() => setTarget(null)}>
              Cancel
            </Button>
            <Button
              variant={nextValue ? "primary" : "danger"}
              onClick={() => void submit()}
              disabled={updateFlag.isPending}
            >
              {updateFlag.isPending ? "Saving…" : nextValue ? "Enable flag" : "Disable flag"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
