"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";

import { api } from "@/lib/api";
import { ApiError } from "@/lib/api/errors";
import { useAuth } from "@/lib/auth/auth-context";
import {
  useDemoCandles,
  useDemoMarketStats,
  useDemoOrderBook,
  useInstruments,
  useMarketStatus,
  usePrices,
} from "@/features/market/hooks";
import { useBalance } from "@/features/account/hooks";
import { useCreateOrder, useCancelOrder, useOrders } from "@/features/orders/hooks";
import { useClosePosition, usePositions } from "@/features/positions/hooks";
import { useTrades } from "@/features/trades/hooks";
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
import { Panel, PanelBody, PanelHeader } from "@/components/ui/panel";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Stat } from "@/components/ui/stat";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CandlestickChart } from "@/components/trading/candlestick-chart";
import { OrderBook } from "@/components/trading/order-book";
import { OrderEntry, type OrderDraft } from "@/components/trading/order-entry";
import { OrdersTable, PositionsTable, FillsTable } from "@/components/trading/tables";
import {
  formatDecimal,
  formatPercent,
  formatSigned,
  formatTimestamp,
  isNegativeDecimal,
} from "@/lib/utils";
import type { Order, Position } from "@/types/contract";

const TIMEFRAMES = ["5m", "15m", "1h", "4h", "1d"] as const;

export function TerminalView({ symbol }: { symbol: string }) {
  const router = useRouter();
  const { user } = useAuth();
  const [timeframe, setTimeframe] = useState<string>("15m");
  const [closeTarget, setCloseTarget] = useState<Position | null>(null);
  const [cancelTarget, setCancelTarget] = useState<Order | null>(null);
  const [reason, setReason] = useState("");

  const instrumentsQuery = useInstruments();
  const pricesQuery = usePrices();
  const statusQuery = useMarketStatus();
  const balanceQuery = useBalance();
  const positionsQuery = usePositions();
  const ordersQuery = useOrders({ status: ["OPEN", "PARTIALLY_FILLED", "PENDING_TRIGGER"] });
  const candlesQuery = useDemoCandles(symbol, timeframe);
  const bookQuery = useDemoOrderBook(symbol);
  const statsQuery = useDemoMarketStats(symbol);

  const instruments = instrumentsQuery.data?.data ?? [];
  const instrument = instruments.find((candidate) => candidate.symbol === symbol);
  const fillsQuery = useTrades(instrument ? { instrumentId: instrument.id } : {});

  const createOrder = useCreateOrder();
  const cancelOrder = useCancelOrder();
  const closePosition = useClosePosition();

  const price = pricesQuery.data?.data.find((candidate) => candidate.symbol === symbol);
  const stats = statsQuery.data;
  const positions = positionsQuery.data?.data ?? [];
  const openOrders = ordersQuery.data?.data ?? [];
  const fills = fillsQuery.data?.data ?? [];
  const tradingEnabled = statusQuery.data?.tradingEnabled ?? false;

  async function handleSubmitOrder(draft: OrderDraft) {
    if (!instrument) return;
    try {
      await createOrder.mutateAsync({
        clientOrderId: `ord-${user?.id.slice(0, 8) ?? "demo"}-${Date.now().toString(36)}`,
        instrumentId: instrument.id,
        type: draft.type,
        side: draft.side,
        quantity: draft.quantity,
        ...(draft.price ? { price: draft.price } : {}),
        ...(draft.triggerPrice
          ? { triggerPrice: draft.triggerPrice, triggerBy: "MARK_PRICE" as const }
          : {}),
        leverage: draft.leverage,
        ...(draft.takeProfit
          ? { takeProfit: { triggerPrice: draft.takeProfit, triggerBy: "MARK_PRICE" as const } }
          : {}),
        ...(draft.stopLoss
          ? { stopLoss: { triggerPrice: draft.stopLoss, triggerBy: "MARK_PRICE" as const } }
          : {}),
      });
      toast.success("Order accepted by the API.");
      createOrder.reset();
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "The order could not be submitted.");
    }
  }

  async function handleCancel() {
    if (!cancelTarget) return;
    try {
      await cancelOrder.mutateAsync(cancelTarget.id);
      toast.success("Cancel request accepted.");
      setCancelTarget(null);
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Cancel failed.");
    }
  }

  async function handleClose() {
    if (!closeTarget) return;
    try {
      await closePosition.mutateAsync({
        positionId: closeTarget.id,
        reason: reason.trim() ? reason.trim() : null,
      });
      toast.success("Position close submitted.");
      setCloseTarget(null);
      setReason("");
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : "Close failed.");
    }
  }

  if (instrumentsQuery.isPending) {
    return (
      <div className="space-y-3 p-4">
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-[420px] w-full" />
      </div>
    );
  }

  if (instrumentsQuery.isError) {
    return (
      <div className="p-4">
        <ErrorState
          error={instrumentsQuery.error}
          title="Markets could not be loaded"
          onRetry={() => void instrumentsQuery.refetch()}
        />
      </div>
    );
  }

  if (!instrument) {
    return (
      <div className="p-4">
        <EmptyState
          title={`Unknown market: ${symbol}`}
          description="This symbol is not in the instrument catalogue returned by the API."
          action={
            <Button variant="secondary" onClick={() => router.push("/markets")}>
              Browse markets
            </Button>
          }
        />
      </div>
    );
  }

  return (
    <div className="space-y-3 p-3 sm:p-4">
      <div className="flex flex-wrap items-center gap-3">
        <Select
          aria-label="Select market"
          value={symbol}
          onValueChange={(value) => router.push(`/trade/${value}`)}
          options={instruments.map((item) => ({ value: item.symbol, label: item.symbol }))}
          className="w-40"
        />
        <div className="flex items-baseline gap-2">
          <span className="numeric text-lg font-medium">
            {formatDecimal(price?.lastPrice, { maxFractionDigits: 2, minFractionDigits: 2 })}
          </span>
          {stats ? (
            <span
              className={`numeric text-xs ${isNegativeDecimal(stats.change24hPercent) ? "text-negative" : "text-brand"}`}
            >
              {formatPercent(stats.change24hPercent)}
            </span>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          <Badge tone={price?.isStale ? "warning" : "positive"}>
            {price?.isStale ? "Stale quote" : "Live quote"}
          </Badge>
          <Badge tone="outline">{price?.priceSource ?? "NONE"}</Badge>
          {api.demo ? <Badge tone="warning">Demo</Badge> : null}
        </div>
        <div className="ml-auto flex items-center gap-3 text-[0.6875rem] text-faint">
          <span>
            Mark{" "}
            <span className="numeric text-muted">
              {formatDecimal(price?.markPrice, { maxFractionDigits: 2, minFractionDigits: 2 })}
            </span>
          </span>
          <span>Updated {formatTimestamp(price?.updatedAt)}</span>
        </div>
      </div>

      {!tradingEnabled ? (
        <div className="rounded-md border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-warning">
          Order entry is disabled: <code className="font-mono">GET /api/market/status</code> reports{" "}
          {statusQuery.isPending ? "loading…" : "tradingEnabled = false"}.
        </div>
      ) : null}

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <Stat
          label="Equity"
          value={
            balanceQuery.isPending
              ? "…"
              : `${formatDecimal(balanceQuery.data?.equity)} ${balanceQuery.data?.settlementAsset ?? ""}`
          }
          hint={
            balanceQuery.data ? `Snapshot ${formatTimestamp(balanceQuery.data.asOf)}` : undefined
          }
        />
        <Stat
          label="Free margin"
          value={formatDecimal(balanceQuery.data?.freeMargin)}
          hint="Server-computed, never derived here"
        />
        <Stat
          label="Unrealized PnL"
          value={formatSigned(balanceQuery.data?.unrealizedPnl)}
          tone={
            isNegativeDecimal(balanceQuery.data?.unrealizedPnl)
              ? "negative"
              : balanceQuery.data?.unrealizedPnl
                ? "positive"
                : "neutral"
          }
          hint="Mark-to-market from the balance snapshot"
        />
        <Stat label="Open positions" value={positions.length} hint="Positions with status OPEN" />
      </div>

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-12">
        <Panel className="xl:col-span-8">
          <PanelHeader
            title={`${symbol} · ${timeframe}`}
            description={
              api.demo
                ? "Demo candle series generated locally. Not a live market feed."
                : "No candle endpoint exists in the documented contract."
            }
            actions={
              <div className="flex flex-wrap items-center gap-1">
                {TIMEFRAMES.map((value) => (
                  <button
                    key={value}
                    type="button"
                    onClick={() => setTimeframe(value)}
                    aria-pressed={timeframe === value}
                    className={
                      timeframe === value
                        ? "rounded bg-raised px-2 py-1 text-[0.6875rem] text-foreground"
                        : "rounded px-2 py-1 text-[0.6875rem] text-faint hover:text-foreground"
                    }
                  >
                    {value}
                  </button>
                ))}
              </div>
            }
          />
          <PanelBody className="p-2 sm:p-3">
            {!api.demo ? (
              <EmptyState
                title="Chart unavailable"
                description="Candles are not in docs/API.md. The terminal will render the chart as soon as the contract defines a candle endpoint; nothing is fabricated in API mode."
              />
            ) : candlesQuery.isPending ? (
              <Skeleton className="h-[320px] w-full" />
            ) : candlesQuery.isError ? (
              <ErrorState
                compact
                error={candlesQuery.error}
                onRetry={() => void candlesQuery.refetch()}
              />
            ) : (
              <CandlestickChart candles={candlesQuery.data ?? []} symbol={symbol} />
            )}
          </PanelBody>
        </Panel>

        <div className="space-y-3 xl:col-span-4">
          <Panel>
            <PanelHeader
              title="Order entry"
              description="Intent only — execution, margin and fees are backend concerns."
              actions={api.demo ? <Badge tone="warning">Demo</Badge> : null}
            />
            <PanelBody>
              <OrderEntry
                instrument={instrument}
                tradingEnabled={tradingEnabled}
                submitting={createOrder.isPending}
                serverError={createOrder.error}
                onSubmit={handleSubmitOrder}
                onRetry={() => createOrder.reset()}
              />
            </PanelBody>
          </Panel>

          <Panel>
            <PanelHeader
              title="Order book"
              description={api.demo ? "Simulated depth, regenerated per request." : undefined}
            />
            <OrderBook
              book={bookQuery.data}
              symbol={symbol}
              isPending={bookQuery.isPending}
              isUnavailable={!api.demo}
            />
          </Panel>
        </div>
      </div>

      <Panel>
        <PanelBody className="p-0">
          <Tabs defaultValue="positions">
            <div className="px-2 pt-1">
              <TabsList>
                <TabsTrigger value="positions">Positions ({positions.length})</TabsTrigger>
                <TabsTrigger value="orders">Open orders ({openOrders.length})</TabsTrigger>
                <TabsTrigger value="fills">Trade history ({fills.length})</TabsTrigger>
              </TabsList>
            </div>
            <TabsContent value="positions">
              {positionsQuery.isPending ? (
                <div className="p-4">
                  <Skeleton className="h-24 w-full" />
                </div>
              ) : positionsQuery.isError ? (
                <ErrorState
                  compact
                  error={positionsQuery.error}
                  onRetry={() => void positionsQuery.refetch()}
                />
              ) : (
                <PositionsTable
                  positions={positions}
                  onClose={(position) => setCloseTarget(position)}
                  pendingId={closePosition.isPending ? closeTarget?.id : null}
                  emptyMessage="No open positions for this account."
                />
              )}
            </TabsContent>
            <TabsContent value="orders">
              {ordersQuery.isPending ? (
                <div className="p-4">
                  <Skeleton className="h-24 w-full" />
                </div>
              ) : ordersQuery.isError ? (
                <ErrorState
                  compact
                  error={ordersQuery.error}
                  onRetry={() => void ordersQuery.refetch()}
                />
              ) : (
                <OrdersTable
                  orders={openOrders}
                  onCancel={(order) => setCancelTarget(order)}
                  pendingId={cancelOrder.isPending ? cancelTarget?.id : null}
                  emptyMessage="No working orders."
                />
              )}
            </TabsContent>
            <TabsContent value="fills">
              {fillsQuery.isPending ? (
                <div className="p-4">
                  <Skeleton className="h-24 w-full" />
                </div>
              ) : fillsQuery.isError ? (
                <ErrorState
                  compact
                  error={fillsQuery.error}
                  onRetry={() => void fillsQuery.refetch()}
                />
              ) : (
                <FillsTable fills={fills} emptyMessage="No executions for this market." />
              )}
            </TabsContent>
          </Tabs>
        </PanelBody>
      </Panel>

      <p className="px-1 text-[0.625rem] leading-relaxed text-faint">
        Prices, balances and PnL are rendered exactly as the API returns them. This interface never
        computes margin, liquidation or realized PnL.
      </p>

      <Dialog open={closeTarget !== null} onOpenChange={(open) => !open && setCloseTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Close {closeTarget?.symbol} position?</DialogTitle>
            <DialogDescription>
              A market close is submitted to the backend, which realizes PnL, releases margin and
              cancels protective orders atomically. The reason is informational and optional.
            </DialogDescription>
          </DialogHeader>
          <div className="mt-4 space-y-2">
            <Field label="Reason (optional)" htmlFor="close-reason" hint="At most 140 characters">
              <Input
                id="close-reason"
                value={reason}
                maxLength={140}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Manual close"
              />
            </Field>
            <dl className="grid grid-cols-2 gap-2 rounded border border-line bg-canvas p-2 text-xs">
              <div>
                <dt className="text-faint">Size</dt>
                <dd className="numeric">
                  {formatDecimal(closeTarget?.quantity, { maxFractionDigits: 4 })}
                </dd>
              </div>
              <div>
                <dt className="text-faint">Unrealized PnL</dt>
                <dd className="numeric">{formatSigned(closeTarget?.unrealizedPnl)}</dd>
              </div>
            </dl>
          </div>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setCloseTarget(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              onClick={() => void handleClose()}
              disabled={closePosition.isPending}
            >
              {closePosition.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
              ) : null}
              Close position
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={cancelTarget !== null} onOpenChange={(open) => !open && setCancelTarget(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Cancel order?</DialogTitle>
            <DialogDescription>
              Cancelling releases any remaining reserved margin. The order and its fills remain in
              history with status CANCELED.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="ghost" onClick={() => setCancelTarget(null)}>
              Keep order
            </Button>
            <Button
              variant="danger"
              onClick={() => void handleCancel()}
              disabled={cancelOrder.isPending}
            >
              Cancel order
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
