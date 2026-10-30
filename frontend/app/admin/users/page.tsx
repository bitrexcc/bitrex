"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { Search } from "lucide-react";

import { flattenPages, useAdminUsers } from "@/features/admin/hooks";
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
import { formatDecimal, formatTimestamp, truncate } from "@/lib/utils";
import type { UserStatus } from "@/types/contract";

const STATUS_OPTIONS = [
  { value: "all", label: "All statuses" },
  { value: "ACTIVE", label: "Active" },
  { value: "BLOCKED", label: "Blocked" },
  { value: "SUSPENDED", label: "Suspended" },
];

const POSITION_OPTIONS = [
  { value: "any", label: "Any exposure" },
  { value: "with", label: "With open positions" },
  { value: "without", label: "Without open positions" },
];

export default function AdminUsersPage() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [positions, setPositions] = useState("any");
  const deferredSearch = useDeferredValue(search.trim());

  const users = useAdminUsers({
    q: deferredSearch.length >= 2 ? deferredSearch : undefined,
    status: status === "all" ? undefined : [status as UserStatus],
    hasOpenPositions: positions === "any" ? undefined : positions === "with",
  });
  const rows = flattenPages(users.data);

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Administration"
        title="Users"
        description="Searchable, filtered server-side. Balances are the same derived snapshots the user sees, computed for the target account."
      />

      <Panel>
        <PanelHeader
          title="All users"
          description="Sorted by registration date, newest first."
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-faint"
                  aria-hidden
                />
                <Input
                  value={search}
                  onChange={(event) => setSearch(event.target.value)}
                  placeholder="Email or name"
                  aria-label="Search users"
                  className="h-8 w-44 pl-8 text-xs"
                />
              </div>
              <Select
                aria-label="Filter by status"
                value={status}
                onValueChange={setStatus}
                options={STATUS_OPTIONS}
                className="w-36"
              />
              <Select
                aria-label="Filter by open positions"
                value={positions}
                onValueChange={setPositions}
                options={POSITION_OPTIONS}
                className="w-44"
              />
            </div>
          }
        />

        {users.isError ? (
          <ErrorState
            error={users.error}
            title="Users unavailable"
            description="A 403 here means the server rejected the admin role — this screen does not retry or mask it."
            onRetry={() => void users.refetch()}
          />
        ) : users.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={8} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No users match these filters"
            description="Filters are applied by the API; nothing is filtered or counted in the browser."
            appliedFilters={[
              ...(deferredSearch ? [`q=${deferredSearch}`] : []),
              ...(status === "all" ? [] : [`status=${status}`]),
              ...(positions === "any" ? [] : [`hasOpenPositions=${positions === "with"}`]),
            ]}
            onResetFilters={() => {
              setSearch("");
              setStatus("all");
              setPositions("any");
            }}
          />
        ) : (
          <>
            <Table caption="Registered users">
              <TableHeader>
                <TableRow>
                  <TableHead>User</TableHead>
                  <TableHead>Registered</TableHead>
                  <TableHead>Last activity</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Equity</TableHead>
                  <TableHead className="text-right">Reserved</TableHead>
                  <TableHead className="text-right">Positions</TableHead>
                  <TableHead className="text-right">Orders</TableHead>
                  <TableHead className="text-right">Detail</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((user) => (
                  <TableRow key={user.id}>
                    <TableCell>
                      <div className="min-w-0">
                        <p className="text-sm text-foreground">{user.displayName}</p>
                        <p className="text-[0.6875rem] text-muted">{user.email}</p>
                        <p className="font-mono text-[0.625rem] text-faint">
                          {truncate(user.id, 14)}
                        </p>
                      </div>
                    </TableCell>
                    <TableCell className="text-xs text-muted">
                      {formatTimestamp(user.createdAt)}
                    </TableCell>
                    <TableCell className="text-xs text-muted">
                      {user.lastActivityAt ? formatTimestamp(user.lastActivityAt) : "Never"}
                    </TableCell>
                    <TableCell>
                      <Badge tone={statusTone(user.status)}>{user.status}</Badge>
                    </TableCell>
                    <TableCell className="numeric text-right">
                      {user.balance ? (
                        formatDecimal(user.balance.equity)
                      ) : (
                        <span className="text-faint">no account</span>
                      )}
                    </TableCell>
                    <TableCell className="numeric text-right">
                      {user.balance ? formatDecimal(user.balance.reservedMargin) : "—"}
                    </TableCell>
                    <TableCell className="numeric text-right">{user.openPositionCount}</TableCell>
                    <TableCell className="numeric text-right">{user.openOrderCount}</TableCell>
                    <TableCell className="text-right">
                      <Button asChild size="sm" variant="secondary">
                        <Link href={`/admin/users/${user.id}`}>Open</Link>
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            <div className="flex items-center justify-between border-t border-line px-4 py-2">
              <p className="text-[0.6875rem] text-faint">
                {rows.length} users loaded · cursor pagination
              </p>
              {users.hasNextPage ? (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={users.isFetchingNextPage}
                  onClick={() => void users.fetchNextPage()}
                >
                  {users.isFetchingNextPage ? "Loading…" : "Load more"}
                </Button>
              ) : (
                <span className="text-[0.6875rem] text-faint">End of results</span>
              )}
            </div>
          </>
        )}
      </Panel>

      <p className="px-1 text-[0.6875rem] text-faint">
        Blocking and unblocking happen on the user detail screen, with a required reason and an
        idempotency key. This list never edits user state inline.
      </p>
    </div>
  );
}
