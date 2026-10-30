"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { Search } from "lucide-react";

import { api } from "@/lib/api";
import { useDemoMarketStats, useInstruments, usePrices } from "@/features/market/hooks";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
import { formatDecimal, formatPercent, isNegativeDecimal } from "@/lib/utils";
import type { Instrument } from "@/types/contract";

function DemoStatsCells({ symbol }: { symbol: string }) {
  const stats = useDemoMarketStats(symbol);
  if (!api.demo) {
    return (
      <>
        <TableCell className="text-right text-xs text-faint">—</TableCell>
        <TableCell className="text-right text-xs text-faint">—</TableCell>
        <TableCell className="text-right text-xs text-faint">—</TableCell>
      </>
    );
  }
  if (stats.isPending) {
    return (
      <>
        <TableCell className="text-right text-xs text-faint">…</TableCell>
        <TableCell className="text-right text-xs text-faint">…</TableCell>
        <TableCell className="text-right text-xs text-faint">…</TableCell>
      </>
    );
  }
  if (!stats.data) {
    return (
      <>
        <TableCell className="text-right text-xs text-faint">—</TableCell>
        <TableCell className="text-right text-xs text-faint">—</TableCell>
        <TableCell className="text-right text-xs text-faint">—</TableCell>
      </>
    );
  }
  return (
    <>
      <TableCell
        className={`numeric text-right ${isNegativeDecimal(stats.data.change24hPercent) ? "text-negative" : "text-brand"}`}
      >
        {formatPercent(stats.data.change24hPercent)}
      </TableCell>
      <TableCell className="numeric text-right text-xs text-muted">
        {formatDecimal(stats.data.high24h)} / {formatDecimal(stats.data.low24h)}
      </TableCell>
      <TableCell className="numeric text-right text-xs text-muted">
        {formatDecimal(stats.data.volume24h, { maxFractionDigits: 0 })}
      </TableCell>
    </>
  );
}

export default function MarketsPage() {
  const [search, setSearch] = useState("");
  const deferredSearch = useDeferredValue(search.trim());
  const instruments = useInstruments(deferredSearch.length >= 2 ? deferredSearch : undefined);
  const prices = usePrices();

  const priceBySymbol = new Map((prices.data?.data ?? []).map((price) => [price.symbol, price]));
  const rows: Instrument[] = instruments.data?.data ?? [];

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Market data"
        title="Markets"
        description="Instrument catalogue and quotes from the documented API. Precision limits are shown for input validation; the backend re-validates every order."
        actions={
          <Badge tone={api.demo ? "warning" : "neutral"}>
            {api.demo ? "Demo prices" : "API prices"}
          </Badge>
        }
      />

      <Panel>
        <PanelHeader
          title="Perpetual contracts"
          description={
            api.demo
              ? "24h statistics and depth are demo-only: the contract has no endpoint for them."
              : "24h statistics are not part of the documented contract yet and are hidden in API mode."
          }
          actions={
            <div className="relative">
              <Search
                className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-faint"
                aria-hidden
              />
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search symbol"
                aria-label="Search symbol"
                className="h-8 w-44 pl-8 text-xs"
              />
            </div>
          }
        />

        {instruments.isError ? (
          <ErrorState
            error={instruments.error}
            title="Instruments unavailable"
            onRetry={() => void instruments.refetch()}
          />
        ) : instruments.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={6} />
          </div>
        ) : rows.length === 0 ? (
          <EmptyState
            title="No markets match this search"
            description="Search is sent to the API as a symbol prefix filter."
            appliedFilters={deferredSearch ? [`q=${deferredSearch}`] : []}
            onResetFilters={() => setSearch("")}
          />
        ) : (
          <Table caption="Perpetual futures instruments">
            <TableHeader>
              <TableRow>
                <TableHead>Symbol</TableHead>
                <TableHead className="text-right">Last price</TableHead>
                <TableHead className="text-right">Mark price</TableHead>
                <TableHead className="text-right">24h change</TableHead>
                <TableHead className="text-right">24h high / low</TableHead>
                <TableHead className="text-right">24h volume</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Max leverage</TableHead>
                <TableHead className="text-right">Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((instrument) => {
                const price = priceBySymbol.get(instrument.symbol);
                return (
                  <TableRow key={instrument.id}>
                    <TableCell>
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-foreground">{instrument.symbol}</span>
                        <span className="text-[0.6875rem] text-faint">
                          {instrument.baseAsset}/{instrument.quoteAsset}
                        </span>
                      </div>
                    </TableCell>
                    <TableCell className="numeric text-right">
                      {formatDecimal(price?.lastPrice, {
                        maxFractionDigits: 2,
                        minFractionDigits: 2,
                      })}
                      {price?.isStale ? (
                        <span className="ml-2 text-[0.625rem] text-warning">stale</span>
                      ) : null}
                    </TableCell>
                    <TableCell className="numeric text-right text-muted">
                      {formatDecimal(price?.markPrice, {
                        maxFractionDigits: 2,
                        minFractionDigits: 2,
                      })}
                    </TableCell>
                    <DemoStatsCells symbol={instrument.symbol} />
                    <TableCell>
                      <Badge tone={instrument.status === "ACTIVE" ? "positive" : "warning"}>
                        {instrument.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="numeric text-right">{instrument.maxLeverage}×</TableCell>
                    <TableCell className="text-right">
                      <Button asChild size="sm" variant="secondary">
                        <Link href={`/trade/${instrument.symbol}`}>Trade</Link>
                      </Button>
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        )}
      </Panel>

      <p className="px-1 text-[0.6875rem] text-faint">
        Staleness is a server-computed flag (<code className="font-mono">isStale</code>); the client
        never derives it from the local clock.
      </p>
    </div>
  );
}
