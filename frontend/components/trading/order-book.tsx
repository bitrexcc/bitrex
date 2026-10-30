"use client";

import { Info } from "lucide-react";

import type { DemoOrderBook } from "@/types/contract";
import { formatDecimal } from "@/lib/utils";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";

export function OrderBook({
  book,
  symbol,
  isPending,
  isUnavailable,
}: {
  book: DemoOrderBook | null | undefined;
  symbol: string;
  isPending: boolean;
  isUnavailable: boolean;
}) {
  if (isUnavailable) {
    return (
      <div className="px-4 py-6 text-center">
        <Info className="mx-auto h-5 w-5 text-faint" aria-hidden />
        <p className="mt-2 text-xs font-medium text-foreground">Order book unavailable</p>
        <p className="mt-1 text-[0.6875rem] leading-relaxed text-muted">
          <code className="font-mono">docs/API.md</code> defines no market-depth endpoint, so this
          panel stays empty rather than inventing liquidity. See the frontend change request.
        </p>
      </div>
    );
  }

  if (isPending || !book) {
    return (
      <div className="space-y-1.5 p-3" aria-busy="true">
        {Array.from({ length: 10 }).map((_, index) => (
          <Skeleton key={index} className="h-4 w-full" />
        ))}
      </div>
    );
  }

  const quantities = book.bids.concat(book.asks).map((level) => Number(level.quantity));
  const maxQuantity = Math.max(...quantities, 1);

  const renderRow = (
    level: { price: string; quantity: string },
    side: "bid" | "ask",
    index: number,
  ) => {
    const depth = Math.min(100, (Number(level.quantity) / maxQuantity) * 100);
    return (
      <div
        key={`${side}-${level.price}-${index}`}
        className="relative grid grid-cols-2 px-3 py-[3px] text-[0.6875rem]"
      >
        <span
          aria-hidden
          className={
            side === "bid"
              ? "absolute inset-y-0 right-0 bg-brand/10"
              : "absolute inset-y-0 right-0 bg-negative/10"
          }
          style={{ width: `${depth}%` }}
        />
        <span className={`numeric relative ${side === "bid" ? "text-brand" : "text-negative"}`}>
          {formatDecimal(level.price, { maxFractionDigits: 2, minFractionDigits: 2 })}
        </span>
        <span className="numeric relative text-right text-muted">
          {formatDecimal(level.quantity, { maxFractionDigits: 3, minFractionDigits: 3 })}
        </span>
      </div>
    );
  };

  return (
    <div className="pb-2">
      <div className="grid grid-cols-2 px-3 pb-1 text-[0.625rem] uppercase tracking-wide text-faint">
        <span>Price (USDT)</span>
        <span className="text-right">Size</span>
      </div>
      <div aria-label={`Demo asks for ${symbol}`}>
        {[...book.asks].reverse().map((level, index) => renderRow(level, "ask", index))}
      </div>
      <div className="my-1 flex items-center justify-between border-y border-line px-3 py-1.5">
        <span className="text-[0.625rem] uppercase tracking-wide text-faint">Demo depth</span>
        <span className="text-[0.625rem] text-warning">Simulated</span>
      </div>
      <div aria-label={`Demo bids for ${symbol}`}>
        {book.bids.map((level, index) => renderRow(level, "bid", index))}
      </div>
    </div>
  );
}

export function OrderBookPlaceholder() {
  return (
    <EmptyState
      icon={<Info className="h-6 w-6" aria-hidden />}
      title="No depth endpoint"
      description="The documented contract has no order-book endpoint, so no depth is shown in API mode."
    />
  );
}
