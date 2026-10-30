"use client";

import { useDeferredValue, useState } from "react";
import { Copy, Search } from "lucide-react";
import { toast } from "sonner";

import { flattenPages, useAdminEvents } from "@/features/admin/hooks";
import { useInitialSearchParam } from "@/lib/hooks/use-initial-search-param";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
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
import type { EventRecord } from "@/types/contract";

export default function AdminEventsPage() {
  const initialUser = useInitialSearchParam("userId");
  const [eventType, setEventType] = useState("");
  const [userId, setUserId] = useState(initialUser);
  const [correlationId, setCorrelationId] = useState("");
  const [selected, setSelected] = useState<EventRecord | null>(null);

  const deferredEventType = useDeferredValue(eventType.trim());
  const deferredUserId = useDeferredValue(userId.trim());
  const deferredCorrelation = useDeferredValue(correlationId.trim());

  const events = useAdminEvents({
    eventType: deferredEventType ? [deferredEventType] : undefined,
    userId: deferredUserId || undefined,
    correlationId: deferredCorrelation || undefined,
  });
  const rows = flattenPages(events.data);

  async function copy(value: string, label: string) {
    try {
      await navigator.clipboard.writeText(value);
      toast.success(`${label} copied.`);
    } catch {
      toast.error("Clipboard access was denied by the browser.");
    }
  }

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Administration"
        title="Event explorer"
        description="Newest by global sequence. occurredAt is business time; recordedAt is persistence time — they are not interchangeable."
      />

      <Panel>
        <PanelHeader
          title="Event feed"
          description="Filters are server-side. Payloads are redacted at write time and rendered as plain text."
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-faint"
                  aria-hidden
                />
                <Input
                  value={eventType}
                  onChange={(event) => setEventType(event.target.value)}
                  placeholder="event.type.v1"
                  aria-label="Filter by event type"
                  className="h-8 w-44 pl-8 text-xs"
                />
              </div>
              <Input
                value={userId}
                onChange={(event) => setUserId(event.target.value)}
                placeholder="User id"
                aria-label="Filter by user id"
                className="h-8 w-52 text-xs"
              />
              <Input
                value={correlationId}
                onChange={(event) => setCorrelationId(event.target.value)}
                placeholder="Correlation id"
                aria-label="Filter by correlation id"
                className="h-8 w-40 text-xs"
              />
            </div>
          }
        />

        {events.isError ? (
          <ErrorState
            error={events.error}
            title="Events unavailable"
            onRetry={() => void events.refetch()}
          />
        ) : events.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={8} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No events in this window"
            description="Filters and the time window are applied by the API; there is no client-side scan."
            appliedFilters={[
              ...(deferredEventType ? [`eventType=${deferredEventType}`] : []),
              ...(deferredUserId ? [`userId=${deferredUserId}`] : []),
              ...(deferredCorrelation ? [`correlationId=${deferredCorrelation}`] : []),
            ]}
            onResetFilters={() => {
              setEventType("");
              setUserId("");
              setCorrelationId("");
            }}
          />
        ) : (
          <>
            <Table caption="Event log">
              <TableHeader>
                <TableRow>
                  <TableHead className="text-right">Seq</TableHead>
                  <TableHead>Occurred</TableHead>
                  <TableHead>Event type</TableHead>
                  <TableHead>Aggregate</TableHead>
                  <TableHead>User</TableHead>
                  <TableHead>Correlation</TableHead>
                  <TableHead className="text-right">Payload</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((event) => (
                  <TableRow key={event.eventId}>
                    <TableCell className="numeric text-right text-xs text-faint">
                      {event.sequence}
                    </TableCell>
                    <TableCell className="text-xs text-muted">
                      {formatTimestamp(event.occurredAt)}
                    </TableCell>
                    <TableCell className="font-mono text-xs text-foreground">
                      {event.eventType}
                    </TableCell>
                    <TableCell className="text-xs text-muted">
                      {event.aggregateType} · {truncate(event.aggregateId, 10)}
                      <span className="ml-1 text-faint">v{event.aggregateVersion}</span>
                    </TableCell>
                    <TableCell className="font-mono text-[0.6875rem] text-muted">
                      {event.userId ? truncate(event.userId, 10) : "—"}
                    </TableCell>
                    <TableCell className="font-mono text-[0.6875rem] text-muted">
                      {event.correlationId ? truncate(event.correlationId, 14) : "—"}
                    </TableCell>
                    <TableCell className="text-right">
                      <Button size="sm" variant="ghost" onClick={() => setSelected(event)}>
                        Inspect
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <div className="flex items-center justify-between border-t border-line px-4 py-2">
              <p className="text-[0.6875rem] text-faint">{rows.length} events loaded</p>
              {events.hasNextPage ? (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={events.isFetchingNextPage}
                  onClick={() => void events.fetchNextPage()}
                >
                  {events.isFetchingNextPage ? "Loading…" : "Load more"}
                </Button>
              ) : (
                <span className="text-[0.6875rem] text-faint">End of feed</span>
              )}
            </div>
          </>
        )}
      </Panel>

      <Dialog open={selected !== null} onOpenChange={(open) => !open && setSelected(null)}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle className="font-mono text-sm">{selected?.eventType}</DialogTitle>
            <DialogDescription>
              sequence {selected?.sequence} · schema v{selected?.schemaVersion} · aggregate{" "}
              {selected?.aggregateType}
            </DialogDescription>
          </DialogHeader>

          <div className="mt-4 space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-2 rounded border border-line bg-canvas p-3">
              {[
                ["Event id", selected?.eventId],
                ["Aggregate id", selected?.aggregateId],
                ["Aggregate version", String(selected?.aggregateVersion ?? "")],
                ["User", selected?.userId ?? "system"],
                ["Occurred", formatTimestamp(selected?.occurredAt)],
                ["Recorded", formatTimestamp(selected?.recordedAt)],
                ["Correlation", selected?.correlationId ?? "—"],
                ["Causation", selected?.causationId ?? "—"],
              ].map(([label, value]) => (
                <div key={label} className="min-w-0">
                  <p className="text-[0.625rem] uppercase tracking-wide text-faint">{label}</p>
                  <p className="truncate font-mono text-[0.6875rem] text-foreground" title={value}>
                    {value}
                  </p>
                </div>
              ))}
            </div>

            <div className="flex items-center justify-between">
              <p className="text-[0.625rem] uppercase tracking-wide text-faint">
                Payload (redacted)
              </p>
              <Badge tone="neutral">Read-only</Badge>
            </div>
            <pre className="scroll-thin max-h-72 overflow-auto rounded border border-line bg-canvas p-3 font-mono text-[0.6875rem] text-muted">
              {JSON.stringify(selected?.payload ?? {}, null, 2)}
            </pre>

            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="secondary"
                onClick={() => selected && void copy(selected.eventId, "Event id")}
              >
                <Copy className="h-3.5 w-3.5" aria-hidden /> Copy event id
              </Button>
              {selected?.correlationId ? (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => void copy(selected.correlationId ?? "", "Correlation id")}
                >
                  <Copy className="h-3.5 w-3.5" aria-hidden /> Copy correlation id
                </Button>
              ) : null}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
