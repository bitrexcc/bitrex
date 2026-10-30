"use client";

import { useState } from "react";
import { Database, Radio } from "lucide-react";

import { flattenPages, useAdminErrors, useAdminSystemStatus } from "@/features/admin/hooks";
import { Badge, statusTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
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
import { formatTimestamp } from "@/lib/utils";
import type { ErrorSeverity } from "@/types/contract";

const SEVERITY_OPTIONS = [
  { value: "all", label: "All severities" },
  { value: "DEBUG", label: "Debug" },
  { value: "INFO", label: "Info" },
  { value: "WARNING", label: "Warning" },
  { value: "ERROR", label: "Error" },
  { value: "CRITICAL", label: "Critical" },
];

export default function AdminSystemPage() {
  const [severity, setSeverity] = useState("all");
  const status = useAdminSystemStatus();
  const errors = useAdminErrors({
    severity: severity === "all" ? undefined : [severity as ErrorSeverity],
  });
  const rows = flattenPages(errors.data);

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Administration"
        title="System health"
        description="Dependency state and a redacted error log. Polling only — the contract defines no stream."
        actions={
          <Button size="sm" variant="secondary" onClick={() => void status.refetch()}>
            Refresh
          </Button>
        }
      />

      {status.isError ? (
        <ErrorState
          error={status.error}
          title="System status unavailable"
          description="If the database is down, this endpoint may fail too — the screen reports the failure instead of showing an empty tile."
          onRetry={() => void status.refetch()}
        />
      ) : status.isPending ? (
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="rounded-panel border border-line bg-surface p-4">
              <PanelSkeleton rows={1} />
            </div>
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-panel border border-line bg-surface p-4">
            <p className="flex items-center gap-1.5 text-[0.6875rem] uppercase tracking-wide text-faint">
              <Database className="h-3.5 w-3.5" aria-hidden /> Database
            </p>
            <p className="mt-2 flex items-center gap-2">
              <Badge tone={statusTone(status.data?.database.status ?? "")}>
                {status.data?.database.status}
              </Badge>
              <span className="numeric text-xs text-muted">
                {status.data?.database.latencyMs} ms
              </span>
            </p>
          </div>
          <div className="rounded-panel border border-line bg-surface p-4">
            <p className="flex items-center gap-1.5 text-[0.6875rem] uppercase tracking-wide text-faint">
              <Radio className="h-3.5 w-3.5" aria-hidden /> Market data
            </p>
            <p className="mt-2 flex items-center gap-2">
              <Badge tone={statusTone(status.data?.marketData.status ?? "")}>
                {status.data?.marketData.status}
              </Badge>
              <span className="text-xs text-muted">{status.data?.marketData.provider}</span>
            </p>
            <p className="mt-1 text-[0.625rem] text-faint">
              Staleness {status.data?.marketData.stalenessSeconds}s · last update{" "}
              {formatTimestamp(status.data?.marketData.lastUpdateAt)}
            </p>
          </div>
          <div className="rounded-panel border border-line bg-surface p-4">
            <p className="text-[0.6875rem] uppercase tracking-wide text-faint">Trading</p>
            <p className="mt-2">
              <Badge tone={status.data?.tradingEnabled ? "positive" : "warning"}>
                {status.data?.tradingEnabled ? "Enabled" : "Disabled"}
              </Badge>
            </p>
            <p className="mt-1 text-[0.625rem] text-faint">Read-only kill-switch state</p>
          </div>
          <div className="rounded-panel border border-line bg-surface p-4">
            <p className="text-[0.6875rem] uppercase tracking-wide text-faint">Build</p>
            <p className="mt-2 text-xs text-foreground">{status.data?.appVersion}</p>
            <p className="mt-1 text-[0.625rem] text-faint">
              Uptime {status.data?.uptimeSeconds}s · {formatTimestamp(status.data?.serverTime)}
            </p>
          </div>
        </div>
      )}

      <Panel>
        <PanelHeader
          title="Error log"
          description="Redacted at write time. The UI cannot and must not reconstruct removed values."
          actions={
            <Select
              aria-label="Filter by severity"
              value={severity}
              onValueChange={setSeverity}
              options={SEVERITY_OPTIONS}
              className="w-40"
            />
          }
        />

        {errors.isError ? (
          <ErrorState
            error={errors.error}
            title="Error log unavailable"
            onRetry={() => void errors.refetch()}
          />
        ) : errors.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={6} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No errors in this filter"
            description="An empty log is rendered as empty — not as a healthy system claim."
            appliedFilters={severity === "all" ? [] : [`severity=${severity}`]}
            onResetFilters={() => setSeverity("all")}
          />
        ) : (
          <>
            <Table caption="Redacted error log">
              <TableHeader>
                <TableRow>
                  <TableHead>Occurred</TableHead>
                  <TableHead>Severity</TableHead>
                  <TableHead>Message</TableHead>
                  <TableHead>Code</TableHead>
                  <TableHead>Request id</TableHead>
                  <TableHead>Correlation id</TableHead>
                  <TableHead>Metadata</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((error) => (
                  <TableRow key={error.id}>
                    <TableCell className="text-xs text-muted">
                      {formatTimestamp(error.occurredAt)}
                    </TableCell>
                    <TableCell>
                      <Badge tone={statusTone(error.severity)}>{error.severity}</Badge>
                    </TableCell>
                    <TableCell
                      className="max-w-[22rem] truncate text-xs text-muted"
                      title={error.message}
                    >
                      {error.message}
                    </TableCell>
                    <TableCell className="font-mono text-[0.6875rem] text-muted">
                      {error.errorCode ?? "—"}
                    </TableCell>
                    <TableCell className="font-mono text-[0.6875rem] text-muted">
                      {error.requestId ?? "—"}
                    </TableCell>
                    <TableCell className="font-mono text-[0.6875rem] text-muted">
                      {error.correlationId ?? "—"}
                    </TableCell>
                    <TableCell>
                      <details className="text-[0.6875rem] text-muted">
                        <summary className="cursor-pointer text-faint hover:text-foreground">
                          View
                        </summary>
                        <pre className="scroll-thin mt-1 max-w-xs overflow-auto rounded border border-line bg-canvas p-2 font-mono">
                          {JSON.stringify(error.metadata, null, 2)}
                        </pre>
                      </details>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <div className="flex items-center justify-between border-t border-line px-4 py-2">
              <p className="text-[0.6875rem] text-faint">{rows.length} errors loaded</p>
              {errors.hasNextPage ? (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={errors.isFetchingNextPage}
                  onClick={() => void errors.fetchNextPage()}
                >
                  {errors.isFetchingNextPage ? "Loading…" : "Load more"}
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
