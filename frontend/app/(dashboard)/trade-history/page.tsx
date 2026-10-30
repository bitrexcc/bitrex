"use client";

import { useState } from "react";

import { useInstruments } from "@/features/market/hooks";
import { useTrades } from "@/features/trades/hooks";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { ErrorState } from "@/components/ui/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { Select } from "@/components/ui/select";
import { PanelSkeleton } from "@/components/ui/skeleton";
import { FillsTable } from "@/components/trading/tables";

export default function TradeHistoryPage() {
  const [symbol, setSymbol] = useState<string>("all");
  const instruments = useInstruments();
  const instrument = instruments.data?.data.find((candidate) => candidate.symbol === symbol);
  const trades = useTrades(instrument ? { instrumentId: instrument.id } : {});

  const options = [
    { value: "all", label: "All instruments" },
    ...(instruments.data?.data ?? []).map((item) => ({ value: item.symbol, label: item.symbol })),
  ];

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Executions"
        title="Trade history"
        description="Fills are immutable executions — never edited to reflect a later position change. A trade is not an order."
        actions={
          <Select
            aria-label="Filter by instrument"
            value={symbol}
            onValueChange={setSymbol}
            options={options}
            className="w-44"
          />
        }
      />

      <Panel>
        <PanelHeader
          title="Executions"
          description="Newest first, server-sorted by executedAt then id."
          actions={
            <Button size="sm" variant="ghost" onClick={() => void trades.refetch()}>
              Refresh
            </Button>
          }
        />

        {trades.isError ? (
          <ErrorState
            error={trades.error}
            title="Executions unavailable"
            onRetry={() => void trades.refetch()}
          />
        ) : trades.isPending ? (
          <div className="p-4">
            <PanelSkeleton rows={6} />
          </div>
        ) : (trades.data?.data.length ?? 0) === 0 ? (
          <EmptyState
            title="No executions"
            description="Fills appear after the backend matches an order. No fills are fabricated."
            appliedFilters={symbol === "all" ? [] : [`instrument=${symbol}`]}
            onResetFilters={() => setSymbol("all")}
          />
        ) : (
          <>
            <FillsTable fills={trades.data?.data ?? []} />
            <div className="flex items-center justify-between border-t border-line px-4 py-2 text-[0.6875rem] text-faint">
              <span>{trades.data?.data.length ?? 0} executions returned</span>
              <span>
                {trades.data?.pagination.hasMore
                  ? "More executions exist; the contract returns a cursor for the next page."
                  : "End of results"}
              </span>
            </div>
          </>
        )}
      </Panel>

      <p className="px-1 text-[0.6875rem] text-faint">
        Realized PnL is shown only when the API provides it; opening fills return{" "}
        <code className="font-mono">null</code> and are rendered as an em dash.
      </p>
    </div>
  );
}
