"use client";

import { useDeferredValue, useState } from "react";

import { flattenPages, useAdminActions } from "@/features/admin/hooks";
import { useInitialSearchParam } from "@/lib/hooks/use-initial-search-param";
import { Badge, statusTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Select } from "@/components/ui/select";
import { PanelSkeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatTimestamp, truncate } from "@/lib/utils";

const OUTCOME_OPTIONS = [
  { value: "all", label: "All outcomes" },
  { value: "SUCCESS", label: "Success" },
  { value: "FAILURE", label: "Failure" },
  { value: "DENIED", label: "Denied" },
];

export default function AdminAuditPage() {
  const initialTarget = useInitialSearchParam("targetId");
  const [targetId, setTargetId] = useState(initialTarget);
  const [outcome, setOutcome] = useState("all");
  const deferredTarget = useDeferredValue(targetId.trim());

  const actions = useAdminActions({
    targetId: deferredTarget || undefined,
    outcome: outcome === "all" ? undefined : [outcome],
  });
  const rows = flattenPages(actions.data);

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Administration"
        title="Audit trail"
        description="Append-only evidence of administrative actions, including failures and denials. Records cannot be edited or removed from this panel."
      />

      <Panel>
        <PanelHeader
          title="Admin actions"
          description="Newest first by occurredAt, then id."
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Input
                value={targetId}
                onChange={(event) => setTargetId(event.target.value)}
                placeholder="Target id"
                aria-label="Filter by target id"
                className="h-8 w-56 text-xs"
              />
              <Select
                aria-label="Filter by outcome"
                value={outcome}
                onValueChange={setOutcome}
                options={OUTCOME_OPTIONS}
                className="w-36"
              />
            </div>
          }
        />

        {actions.isError ? (
          <ErrorState
            error={actions.error}
            title="Audit trail unavailable"
            onRetry={() => void actions.refetch()}
          />
        ) : actions.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={8} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No audit records"
            description="Denied and failed attempts are included by default, so an empty trail means no attempts matched."
            appliedFilters={[
              ...(deferredTarget ? [`targetId=${deferredTarget}`] : []),
              ...(outcome === "all" ? [] : [`outcome=${outcome}`]),
            ]}
            onResetFilters={() => {
              setTargetId("");
              setOutcome("all");
            }}
          />
        ) : (
          <>
            <Table caption="Administrative audit trail">
              <TableHeader>
                <TableRow>
                  <TableHead>Occurred</TableHead>
                  <TableHead>Actor</TableHead>
                  <TableHead>Action</TableHead>
                  <TableHead>Target</TableHead>
                  <TableHead>Outcome</TableHead>
                  <TableHead>Reason</TableHead>
                  <TableHead>Correlation</TableHead>
                  <TableHead>Metadata</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((action) => (
                  <TableRow key={action.id}>
                    <TableCell className="text-xs text-muted">
                      {formatTimestamp(action.occurredAt)}
                    </TableCell>
                    <TableCell className="text-xs">
                      <span className="block text-foreground">{action.actorEmail}</span>
                      <span className="font-mono text-[0.625rem] text-faint">
                        {truncate(action.actorUserId, 10)}
                      </span>
                    </TableCell>
                    <TableCell className="font-mono text-[0.6875rem] text-foreground">
                      {action.action}
                    </TableCell>
                    <TableCell className="text-xs text-muted">
                      {action.targetType}
                      <span className="block font-mono text-[0.625rem] text-faint">
                        {action.targetId ? truncate(action.targetId, 12) : "—"}
                      </span>
                    </TableCell>
                    <TableCell>
                      <Badge tone={statusTone(action.outcome)}>{action.outcome}</Badge>
                    </TableCell>
                    <TableCell
                      className="max-w-[16rem] truncate text-xs text-muted"
                      title={action.reason ?? undefined}
                    >
                      {action.reason ?? "—"}
                    </TableCell>
                    <TableCell className="font-mono text-[0.625rem] text-faint">
                      {action.correlationId ?? "—"}
                    </TableCell>
                    <TableCell>
                      <details className="text-[0.6875rem] text-muted">
                        <summary className="cursor-pointer text-faint hover:text-foreground">
                          View
                        </summary>
                        <pre className="scroll-thin mt-1 max-w-xs overflow-auto rounded border border-line bg-canvas p-2 font-mono">
                          {JSON.stringify(action.metadata, null, 2)}
                        </pre>
                      </details>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <div className="flex items-center justify-between border-t border-line px-4 py-2">
              <p className="text-[0.6875rem] text-faint">
                {rows.length} records loaded · recorded time is shown in details where relevant
              </p>
              {actions.hasNextPage ? (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={actions.isFetchingNextPage}
                  onClick={() => void actions.fetchNextPage()}
                >
                  {actions.isFetchingNextPage ? "Loading…" : "Load more"}
                </Button>
              ) : (
                <span className="text-[0.6875rem] text-faint">End of trail</span>
              )}
            </div>
          </>
        )}
      </Panel>

      <p className="px-1 text-[0.6875rem] text-faint">
        Reasons are mandatory on mutations because the audit trail must explain intent, not only
        outcome. See docs/SECURITY.md §6.
      </p>
    </div>
  );
}
