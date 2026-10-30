"use client";

import Link from "next/link";
import { Activity, ArrowUpRight, Database, Radio, Users } from "lucide-react";

import {
  useAdminEvents,
  useAdminSystemStatus,
  useAdminTradeStats,
  flattenPages,
} from "@/features/admin/hooks";
import { Badge, statusTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { PanelSkeleton } from "@/components/ui/skeleton";
import { Stat } from "@/components/ui/stat";
import { formatDecimal, formatTimestamp, titleCase, truncate } from "@/lib/utils";

export default function AdminOverviewPage() {
  const stats = useAdminTradeStats({});
  const system = useAdminSystemStatus();
  const events = useAdminEvents({});
  const recentEvents = flattenPages(events.data).slice(0, 8);

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Administration"
        title="Overview"
        description="Aggregates and dependency health from documented admin endpoints. Every number states its definition; no figure is computed in the browser."
        actions={
          <Button asChild size="sm" variant="secondary">
            <Link href="/admin/system">System health</Link>
          </Button>
        }
      />

      {stats.isError ? (
        <ErrorState
          error={stats.error}
          title="Statistics unavailable"
          onRetry={() => void stats.refetch()}
        />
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
              hint={`Σ fill notional · ${stats.data?.window.from ? formatTimestamp(stats.data.window.from) : "—"} → ${stats.data?.window.to ? formatTimestamp(stats.data.window.to) : "—"}`}
              icon={<Activity className="h-3.5 w-3.5" aria-hidden />}
            />
            <Stat
              label="Fills"
              value={stats.data?.totalFills.toLocaleString("en-US") ?? "—"}
              hint="Count of executions in the window"
            />
            <Stat
              label="Active users"
              value={stats.data?.activeUsers.toLocaleString("en-US") ?? "—"}
              hint="Distinct users with at least one fill"
              icon={<Users className="h-3.5 w-3.5" aria-hidden />}
            />
            <Stat
              label="Open exposure"
              value={`${stats.data?.openPositions ?? "—"} pos · ${stats.data?.openOrderCount ?? "—"} orders`}
              hint="Point-in-time, not windowed"
            />
          </div>
          <p className="px-1 text-[0.6875rem] text-faint">
            Registered-user totals and daily realized PnL are not exposed by any documented
            endpoint, so they are not shown here. Window: {formatTimestamp(stats.data?.window.from)}{" "}
            → {formatTimestamp(stats.data?.window.to)}.
          </p>
        </>
      )}

      <div className="grid gap-3 lg:grid-cols-2">
        <Panel>
          <PanelHeader
            title="System status"
            description="GET /api/admin/system/status · polled every 30s"
            actions={
              system.data ? (
                <Badge tone={statusTone(system.data.database.status)}>
                  {system.data.database.status}
                </Badge>
              ) : null
            }
          />
          {system.isError ? (
            <ErrorState compact error={system.error} onRetry={() => void system.refetch()} />
          ) : system.isPending ? (
            <div className="p-4">
              <PanelSkeleton rows={4} />
            </div>
          ) : (
            <div className="grid gap-3 p-4 sm:grid-cols-2">
              <div className="rounded border border-line bg-canvas p-3">
                <p className="flex items-center gap-1.5 text-[0.6875rem] uppercase tracking-wide text-faint">
                  <Database className="h-3.5 w-3.5" aria-hidden /> Database
                </p>
                <p className="mt-1 text-sm">
                  <Badge tone={statusTone(system.data?.database.status ?? "")}>
                    {system.data?.database.status}
                  </Badge>
                  <span className="numeric ml-2 text-xs text-muted">
                    {system.data?.database.latencyMs} ms
                  </span>
                </p>
              </div>
              <div className="rounded border border-line bg-canvas p-3">
                <p className="flex items-center gap-1.5 text-[0.6875rem] uppercase tracking-wide text-faint">
                  <Radio className="h-3.5 w-3.5" aria-hidden /> Market data
                </p>
                <p className="mt-1 text-sm">
                  <Badge tone={statusTone(system.data?.marketData.status ?? "")}>
                    {system.data?.marketData.status}
                  </Badge>
                  <span className="ml-2 text-xs text-muted">
                    {system.data?.marketData.provider}
                  </span>
                </p>
                <p className="mt-1 text-[0.6875rem] text-faint">
                  Staleness {system.data?.marketData.stalenessSeconds}s (server-measured)
                </p>
              </div>
              <div className="rounded border border-line bg-canvas p-3">
                <p className="text-[0.6875rem] uppercase tracking-wide text-faint">Trading</p>
                <p className="mt-1">
                  <Badge tone={system.data?.tradingEnabled ? "positive" : "warning"}>
                    {system.data?.tradingEnabled ? "Enabled" : "Disabled"}
                  </Badge>
                </p>
                <p className="mt-1 text-[0.6875rem] text-faint">Read-only kill-switch state</p>
              </div>
              <div className="rounded border border-line bg-canvas p-3">
                <p className="text-[0.6875rem] uppercase tracking-wide text-faint">Build</p>
                <p className="mt-1 text-xs text-muted">
                  {system.data?.appVersion} · uptime {system.data?.uptimeSeconds}s
                </p>
                <p className="mt-1 text-[0.6875rem] text-faint">
                  Server time {formatTimestamp(system.data?.serverTime)}
                </p>
              </div>
            </div>
          )}
        </Panel>

        <Panel>
          <PanelHeader
            title="Recent events"
            description="Newest by global sequence — evidence, not a highlight reel."
            actions={
              <Button asChild size="sm" variant="ghost">
                <Link href="/admin/events">Explore</Link>
              </Button>
            }
          />
          {events.isError ? (
            <ErrorState compact error={events.error} onRetry={() => void events.refetch()} />
          ) : events.isPending ? (
            <div className="p-4">
              <PanelSkeleton rows={6} />
            </div>
          ) : (
            <ul className="divide-y divide-line/70">
              {recentEvents.map((event) => (
                <li
                  key={event.eventId}
                  className="flex items-center justify-between gap-3 px-4 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="truncate font-mono text-[0.6875rem] text-foreground">
                      {event.eventType}
                    </p>
                    <p className="mt-0.5 truncate text-[0.625rem] text-faint">
                      {event.aggregateType} · {truncate(event.aggregateId, 12)} ·{" "}
                      {event.userId ? truncate(event.userId, 8) : "system"}
                    </p>
                  </div>
                  <span className="shrink-0 text-[0.625rem] text-faint">
                    {formatTimestamp(event.occurredAt)}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <div className="border-t border-line px-4 py-2 text-right">
            <Link
              href="/admin/events"
              className="inline-flex items-center gap-1 text-[0.6875rem] text-muted hover:text-foreground"
            >
              Open event explorer <ArrowUpRight className="h-3 w-3" aria-hidden />
            </Link>
          </div>
        </Panel>
      </div>

      <Panel>
        <PanelHeader title="Operator surfaces" />
        <div className="grid gap-2 p-4 sm:grid-cols-2 lg:grid-cols-3">
          {[
            { href: "/admin/users", label: "Users", hint: "Search, inspect, block/unblock" },
            { href: "/admin/orders", label: "Orders", hint: "Cross-user, read-only" },
            { href: "/admin/positions", label: "Positions", hint: "Open exposure, read-only" },
            { href: "/admin/trades", label: "Trades", hint: "Executions and windowed statistics" },
            {
              href: "/admin/feature-flags",
              label: "Feature flags",
              hint: "Toggle with audit reason",
            },
            {
              href: "/admin/audit",
              label: "Audit trail",
              hint: "Every admin action, including denials",
            },
          ].map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded border border-line bg-canvas px-3 py-2.5 transition-colors hover:border-line-strong"
            >
              <span className="flex items-center justify-between text-sm text-foreground">
                {item.label}
                <ArrowUpRight className="h-3.5 w-3.5 text-faint" aria-hidden />
              </span>
              <span className="mt-0.5 block text-[0.6875rem] text-faint">{item.hint}</span>
            </Link>
          ))}
        </div>
      </Panel>

      <p className="px-1 text-[0.6875rem] text-faint">
        Status values are rendered verbatim; {titleCase("ADMIN_REQUIRED")} is enforced by the API,
        not by this route guard.
      </p>
    </div>
  );
}
