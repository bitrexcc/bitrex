"use client";

import Link from "next/link";
import { ArrowUpRight, BarChart3, Layers } from "lucide-react";

import { useAuth } from "@/lib/auth/auth-context";
import { useBalance } from "@/features/account/hooks";
import { useMarketStatus, usePrices } from "@/features/market/hooks";
import { useOrders } from "@/features/orders/hooks";
import { usePositions } from "@/features/positions/hooks";
import { useTrades } from "@/features/trades/hooks";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { PageHeader } from "@/components/layout/page-header";
import { Panel, PanelHeader } from "@/components/ui/panel";
import { PanelSkeleton, Skeleton } from "@/components/ui/skeleton";
import { Stat } from "@/components/ui/stat";
import { FillsTable, OrdersTable, PositionsTable } from "@/components/trading/tables";
import { formatDecimal, formatSigned, formatTimestamp, isNegativeDecimal } from "@/lib/utils";

export default function DashboardPage() {
  const { user } = useAuth();
  const balance = useBalance();
  const positions = usePositions();
  const orders = useOrders({ status: ["OPEN", "PARTIALLY_FILLED", "PENDING_TRIGGER"] });
  const prices = usePrices();
  const status = useMarketStatus();
  const fills = useTrades();

  const openPositions = positions.data?.data ?? [];
  const openOrders = orders.data?.data ?? [];

  return (
    <div className="space-y-4 p-3 sm:p-5">
      <PageHeader
        eyebrow="Paper account"
        title={`Welcome back${user ? `, ${user.displayName}` : ""}`}
        description="Everything below comes from the API. Balances are virtual and derived from the ledger on the server."
        actions={
          <>
            <Badge tone={status.data?.tradingEnabled ? "positive" : "warning"}>
              {status.isPending
                ? "Market status…"
                : status.data?.tradingEnabled
                  ? "Trading enabled"
                  : "Trading disabled"}
            </Badge>
            <Button asChild size="sm" variant="secondary">
              <Link href="/markets">Markets</Link>
            </Button>
            <Button asChild size="sm">
              <Link href="/trade/BTCUSDT">Open terminal</Link>
            </Button>
          </>
        }
      />

      {balance.isError ? (
        <ErrorState
          error={balance.error}
          title="Balance unavailable"
          description="The account snapshot could not be loaded. No zero-value fallback is shown."
          onRetry={() => void balance.refetch()}
        />
      ) : (
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-5">
          {balance.isPending ? (
            Array.from({ length: 5 }).map((_, index) => (
              <div
                key={index}
                className="rounded-panel border border-line bg-surface p-4"
                aria-busy="true"
              >
                <Skeleton className="h-3 w-16" />
                <Skeleton className="mt-3 h-5 w-24" />
              </div>
            ))
          ) : (
            <>
              <Stat
                label="Equity"
                value={`${formatDecimal(balance.data?.equity)} ${balance.data?.settlementAsset ?? ""}`}
                hint={`asOf ${formatTimestamp(balance.data?.asOf)} · ${balance.data?.priceSource ?? "NONE"} prices`}
              />
              <Stat
                label="Collateral"
                value={formatDecimal(balance.data?.collateralBalance)}
                hint="Ledger-derived"
              />
              <Stat
                label="Free margin"
                value={formatDecimal(balance.data?.freeMargin)}
                hint="Server snapshot"
              />
              <Stat
                label="Unrealized PnL"
                value={formatSigned(balance.data?.unrealizedPnl)}
                tone={isNegativeDecimal(balance.data?.unrealizedPnl) ? "negative" : "positive"}
                hint="Mark-to-market, never in the ledger"
              />
              <Stat
                label="Realized PnL"
                value={formatSigned(balance.data?.realizedPnlTotal)}
                tone={isNegativeDecimal(balance.data?.realizedPnlTotal) ? "negative" : "positive"}
                hint="All-time total (the contract has no daily window)"
              />
            </>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-12">
        <Panel className="xl:col-span-8">
          <PanelHeader
            title="Open positions"
            description={`${openPositions.length} open · liquidation prices and PnL are backend values`}
            actions={
              <Button asChild size="sm" variant="ghost">
                <Link href="/positions">All positions</Link>
              </Button>
            }
          />
          {positions.isPending ? (
            <div className="p-4">
              <PanelSkeleton rows={3} />
            </div>
          ) : positions.isError ? (
            <ErrorState compact error={positions.error} onRetry={() => void positions.refetch()} />
          ) : (
            <PositionsTable
              positions={openPositions.slice(0, 5)}
              emptyMessage="No open exposure."
            />
          )}
        </Panel>

        <Panel className="xl:col-span-4">
          <PanelHeader
            title="Markets"
            description="Quotes poll every 15s; staleness comes from the server."
            actions={
              <Button asChild size="sm" variant="ghost">
                <Link href="/markets">All markets</Link>
              </Button>
            }
          />
          {prices.isPending ? (
            <div className="space-y-2 p-4">
              {Array.from({ length: 5 }).map((_, index) => (
                <Skeleton key={index} className="h-7 w-full" />
              ))}
            </div>
          ) : prices.isError ? (
            <ErrorState compact error={prices.error} onRetry={() => void prices.refetch()} />
          ) : (
            <ul className="divide-y divide-line/70">
              {(prices.data?.data ?? []).slice(0, 6).map((price) => (
                <li
                  key={price.instrumentId}
                  className="flex items-center justify-between px-4 py-2"
                >
                  <Link
                    href={`/trade/${price.symbol}`}
                    className="inline-flex items-center gap-1 text-sm text-foreground hover:text-brand"
                  >
                    {price.symbol}
                    <ArrowUpRight className="h-3 w-3 text-faint" aria-hidden />
                  </Link>
                  <span className="flex items-center gap-2">
                    <span className="numeric text-sm">
                      {formatDecimal(price.lastPrice, {
                        maxFractionDigits: 2,
                        minFractionDigits: 2,
                      })}
                    </span>
                    {price.isStale ? <Badge tone="warning">Stale</Badge> : null}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        <Panel>
          <PanelHeader
            title="Working orders"
            description="Status values come from the order state machine"
            actions={
              <Button asChild size="sm" variant="ghost">
                <Link href="/orders">Manage</Link>
              </Button>
            }
          />
          {orders.isPending ? (
            <div className="p-4">
              <PanelSkeleton rows={3} />
            </div>
          ) : orders.isError ? (
            <ErrorState compact error={orders.error} onRetry={() => void orders.refetch()} />
          ) : (
            <OrdersTable orders={openOrders.slice(0, 5)} emptyMessage="No working orders." />
          )}
        </Panel>

        <Panel>
          <PanelHeader
            title="Recent executions"
            description="Fills are immutable; corrections are new ledger entries."
            actions={
              <Button asChild size="sm" variant="ghost">
                <Link href="/trade-history">History</Link>
              </Button>
            }
          />
          {fills.isPending ? (
            <div className="p-4">
              <PanelSkeleton rows={3} />
            </div>
          ) : fills.isError ? (
            <ErrorState compact error={fills.error} onRetry={() => void fills.refetch()} />
          ) : (
            <FillsTable fills={(fills.data?.data ?? []).slice(0, 5)} emptyMessage="No fills yet." />
          )}
        </Panel>
      </div>

      <Panel>
        <PanelHeader title="Demo data notice" />
        <div className="grid gap-3 p-4 text-xs text-muted sm:grid-cols-2">
          <p className="flex items-start gap-2">
            <BarChart3 className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden />
            In demo mode, prices, positions and balances are deterministic fixtures. They are never
            presented as real market data.
          </p>
          <p className="flex items-start gap-2">
            <Layers className="mt-0.5 h-4 w-4 shrink-0 text-faint" aria-hidden />
            The contract does not yet expose candles, depth, 24h statistics or daily realized PnL.
            Screens label those gaps instead of inventing numbers.
          </p>
        </div>
      </Panel>
    </div>
  );
}
