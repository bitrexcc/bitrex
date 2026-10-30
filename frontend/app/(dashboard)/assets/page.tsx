"use client";

import { useState } from "react";

import { useAccount, useBalance, useLedger } from "@/features/account/hooks";
import { Badge, statusTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Select } from "@/components/ui/select";
import { PanelSkeleton, Skeleton } from "@/components/ui/skeleton";
import { Stat } from "@/components/ui/stat";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LedgerTable } from "@/components/trading/tables";
import {
  formatDecimal,
  formatSigned,
  formatTimestamp,
  isNegativeDecimal,
  titleCase,
} from "@/lib/utils";

const ENTRY_TYPES = [
  { value: "all", label: "All entries" },
  { value: "INITIAL_GRANT", label: "Initial grant" },
  { value: "MARGIN_RESERVE", label: "Margin reserve" },
  { value: "MARGIN_RELEASE", label: "Margin release" },
  { value: "REALIZED_PNL", label: "Realized PnL" },
  { value: "FEE", label: "Fee" },
  { value: "FUNDING", label: "Funding" },
  { value: "LIQUIDATION_ADJUSTMENT", label: "Liquidation adjustment" },
  { value: "CORRECTION", label: "Correction" },
];

export default function AssetsPage() {
  const [entryType, setEntryType] = useState("all");
  const balance = useBalance();
  const account = useAccount();
  const ledger = useLedger(entryType === "all" ? undefined : entryType);

  const entries = ledger.data?.pages.flatMap((page) => page.data) ?? [];

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Virtual account"
        title="Assets"
        description="Balances are derived from the append-only ledger on the server. This page never sums entries to invent a total."
        actions={<Badge tone="outline">Settlement: {balance.data?.settlementAsset ?? "—"}</Badge>}
      />

      {balance.isError ? (
        <ErrorState
          error={balance.error}
          title="Balance unavailable"
          onRetry={() => void balance.refetch()}
        />
      ) : balance.isPending ? (
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="rounded-panel border border-line bg-surface p-4">
              <Skeleton className="h-3 w-16" />
              <Skeleton className="mt-3 h-5 w-24" />
            </div>
          ))}
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
            <Stat
              label="Equity"
              value={`${formatDecimal(balance.data?.equity)} ${balance.data?.settlementAsset ?? ""}`}
              hint={`${balance.data?.priceSource ?? "NONE"} prices`}
            />
            <Stat
              label="Collateral"
              value={formatDecimal(balance.data?.collateralBalance)}
              hint="Ledger-derived"
            />
            <Stat label="Reserved margin" value={formatDecimal(balance.data?.reservedMargin)} />
            <Stat
              label="Free margin"
              value={formatDecimal(balance.data?.freeMargin)}
              hint="Computed by the backend under ADR-0012"
            />
            <Stat
              label="Unrealized PnL"
              value={formatSigned(balance.data?.unrealizedPnl)}
              tone={isNegativeDecimal(balance.data?.unrealizedPnl) ? "negative" : "positive"}
            />
            <Stat
              label="Realized PnL"
              value={formatSigned(balance.data?.realizedPnlTotal)}
              tone={isNegativeDecimal(balance.data?.realizedPnlTotal) ? "negative" : "positive"}
            />
            <Stat
              label="Snapshot"
              value={formatTimestamp(balance.data?.asOf)}
              hint="Balances are point-in-time"
            />
            <Stat
              label="Account status"
              value={
                <Badge tone={statusTone(account.data?.status ?? "")}>
                  {account.data?.status ?? "…"}
                </Badge>
              }
            />
          </div>

          <Panel>
            <PanelHeader title="Account" description="GET /api/account" />
            {account.isPending ? (
              <div className="p-4">
                <PanelSkeleton rows={2} />
              </div>
            ) : account.isError ? (
              <ErrorState compact error={account.error} onRetry={() => void account.refetch()} />
            ) : (
              <Table caption="Account details">
                <TableHeader>
                  <TableRow>
                    <TableHead>Account id</TableHead>
                    <TableHead>User id</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead>Settlement asset</TableHead>
                    <TableHead>Created</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow>
                    <TableCell className="font-mono text-xs">{account.data?.id}</TableCell>
                    <TableCell className="font-mono text-xs">{account.data?.userId}</TableCell>
                    <TableCell>
                      <Badge tone={statusTone(account.data?.status ?? "")}>
                        {account.data?.status}
                      </Badge>
                    </TableCell>
                    <TableCell>{account.data?.settlementAsset}</TableCell>
                    <TableCell className="text-xs text-muted">
                      {formatTimestamp(account.data?.createdAt)}
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            )}
          </Panel>
        </>
      )}

      <Panel>
        <PanelHeader
          title="Ledger history"
          description="Immutable entries, newest first. Corrections appear as compensating entries."
          actions={
            <Select
              aria-label="Filter ledger entry type"
              value={entryType}
              onValueChange={setEntryType}
              options={ENTRY_TYPES}
              className="w-44"
            />
          }
        />
        {ledger.isError ? (
          <ErrorState error={ledger.error} onRetry={() => void ledger.refetch()} />
        ) : ledger.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={6} />
          </div>
        ) : entries.length === 0 ? (
          <EmptyState
            title="No ledger entries"
            description="Nothing matches this entry-type filter."
            appliedFilters={entryType === "all" ? [] : [`entryType=${titleCase(entryType)}`]}
            onResetFilters={() => setEntryType("all")}
          />
        ) : (
          <>
            <LedgerTable entries={entries} />
            <div className="flex items-center justify-between border-t border-line px-4 py-2.5">
              <p className="text-[0.6875rem] text-faint">
                {entries.length} entries loaded · paginated with an opaque cursor
              </p>
              {ledger.hasNextPage ? (
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={ledger.isFetchingNextPage}
                  onClick={() => void ledger.fetchNextPage()}
                >
                  {ledger.isFetchingNextPage ? "Loading…" : "Load more"}
                </Button>
              ) : (
                <span className="text-[0.6875rem] text-faint">End of history</span>
              )}
            </div>
          </>
        )}
      </Panel>
    </div>
  );
}
