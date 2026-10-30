"use client";

import Link from "next/link";
import { ArrowUpRight } from "lucide-react";

import { Badge, statusTone } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatAmount, formatDecimal, formatSigned, formatTimestamp, titleCase } from "@/lib/utils";
import type { Fill, LedgerEntry, Order, Position } from "@/types/contract";

function EmptyRow({ colSpan, message }: { colSpan: number; message: string }) {
  return (
    <TableRow>
      <TableCell colSpan={colSpan} className="py-8 text-center text-xs text-muted">
        {message}
      </TableCell>
    </TableRow>
  );
}

export function PositionsTable({
  positions,
  onClose,
  pendingId,
  emptyMessage = "No open positions.",
  showUser = false,
}: {
  positions: Position[];
  onClose?: (position: Position) => void;
  pendingId?: string | null;
  emptyMessage?: string;
  showUser?: boolean;
}) {
  return (
    <Table caption="Positions">
      <TableHeader>
        <TableRow>
          {showUser ? <TableHead>User</TableHead> : null}
          <TableHead>Symbol</TableHead>
          <TableHead>Side</TableHead>
          <TableHead className="text-right">Size</TableHead>
          <TableHead className="text-right">Entry</TableHead>
          <TableHead className="text-right">Mark</TableHead>
          <TableHead className="text-right">Liq. price</TableHead>
          <TableHead className="text-right">Margin</TableHead>
          <TableHead className="text-right">Unrealized PnL</TableHead>
          <TableHead>Mode</TableHead>
          {onClose ? <TableHead className="text-right">Action</TableHead> : null}
        </TableRow>
      </TableHeader>
      <TableBody>
        {positions.length === 0 ? (
          <EmptyRow colSpan={(onClose ? 10 : 9) + (showUser ? 1 : 0)} message={emptyMessage} />
        ) : (
          positions.map((position) => (
            <TableRow key={position.id}>
              {showUser ? (
                <TableCell className="text-xs text-muted">
                  {(position as Position & { userId?: string }).userId ?? "—"}
                </TableCell>
              ) : null}
              <TableCell>
                <Link
                  href={`/trade/${position.symbol}`}
                  className="inline-flex items-center gap-1 font-medium text-foreground hover:text-brand"
                >
                  {position.symbol}
                  <ArrowUpRight className="h-3 w-3 text-faint" aria-hidden />
                </Link>
              </TableCell>
              <TableCell>
                <Badge tone={position.side === "LONG" ? "positive" : "negative"}>
                  {position.side}
                </Badge>
              </TableCell>
              <TableCell className="numeric text-right">
                {formatDecimal(position.quantity, { maxFractionDigits: 4 })}
              </TableCell>
              <TableCell className="numeric text-right">
                {formatDecimal(position.entryPrice)}
              </TableCell>
              <TableCell className="numeric text-right">
                {formatDecimal(position.markPrice)}
                {position.markPrice === null ? null : null}
              </TableCell>
              <TableCell className="numeric text-right">
                {position.liquidationPrice === null ? (
                  <span className="text-faint">not available</span>
                ) : (
                  formatDecimal(position.liquidationPrice)
                )}
              </TableCell>
              <TableCell className="numeric text-right">
                {formatAmount(position.isolatedMargin, "USDT")}
              </TableCell>
              <TableCell
                className={`numeric text-right ${position.unrealizedPnl.startsWith("-") ? "text-negative" : "text-brand"}`}
              >
                {formatSigned(position.unrealizedPnl)}
              </TableCell>
              <TableCell className="text-xs text-muted">
                {position.marginMode} · {position.leverage}×
              </TableCell>
              {onClose ? (
                <TableCell className="text-right">
                  <button
                    type="button"
                    onClick={() => onClose(position)}
                    disabled={pendingId === position.id || position.status !== "OPEN"}
                    className="rounded border border-line px-2 py-1 text-[0.6875rem] text-muted transition-colors hover:border-line-strong hover:text-foreground disabled:opacity-40"
                  >
                    {pendingId === position.id ? "Closing…" : "Close"}
                  </button>
                </TableCell>
              ) : null}
            </TableRow>
          ))
        )}
      </TableBody>
    </Table>
  );
}

export function OrdersTable({
  orders,
  onCancel,
  pendingId,
  emptyMessage = "No orders.",
  showUser = false,
}: {
  orders: Order[];
  onCancel?: (order: Order) => void;
  pendingId?: string | null;
  emptyMessage?: string;
  showUser?: boolean;
}) {
  return (
    <Table caption="Orders">
      <TableHeader>
        <TableRow>
          <TableHead>Created</TableHead>
          {showUser ? <TableHead>User</TableHead> : null}
          <TableHead>Symbol</TableHead>
          <TableHead>Type</TableHead>
          <TableHead>Side</TableHead>
          <TableHead className="text-right">Price</TableHead>
          <TableHead className="text-right">Quantity</TableHead>
          <TableHead className="text-right">Filled</TableHead>
          <TableHead>Status</TableHead>
          {onCancel ? <TableHead className="text-right">Action</TableHead> : null}
        </TableRow>
      </TableHeader>
      <TableBody>
        {orders.length === 0 ? (
          <EmptyRow colSpan={(onCancel ? 9 : 8) + (showUser ? 1 : 0)} message={emptyMessage} />
        ) : (
          orders.map((order) => (
            <TableRow key={order.id}>
              <TableCell className="text-xs text-muted">
                {formatTimestamp(order.createdAt)}
              </TableCell>
              {showUser ? (
                <TableCell className="text-xs text-muted">
                  {(order as Order & { userEmail?: string }).userEmail ?? "—"}
                </TableCell>
              ) : null}
              <TableCell className="font-medium">{order.symbol}</TableCell>
              <TableCell className="text-xs text-muted">{titleCase(order.type)}</TableCell>
              <TableCell>
                <Badge tone={order.side === "BUY" ? "positive" : "negative"}>{order.side}</Badge>
              </TableCell>
              <TableCell className="numeric text-right">
                {order.price ? (
                  formatDecimal(order.price)
                ) : (
                  <span className="text-faint">market</span>
                )}
              </TableCell>
              <TableCell className="numeric text-right">
                {formatDecimal(order.quantity, { maxFractionDigits: 4 })}
              </TableCell>
              <TableCell className="numeric text-right">
                {formatDecimal(order.filledQuantity, { maxFractionDigits: 4 })}
              </TableCell>
              <TableCell>
                <Badge tone={statusTone(order.status)}>{titleCase(order.status)}</Badge>
              </TableCell>
              {onCancel ? (
                <TableCell className="text-right">
                  <button
                    type="button"
                    onClick={() => onCancel(order)}
                    disabled={
                      pendingId === order.id ||
                      !["OPEN", "PARTIALLY_FILLED", "PENDING_TRIGGER"].includes(order.status)
                    }
                    className="rounded border border-line px-2 py-1 text-[0.6875rem] text-muted transition-colors hover:border-line-strong hover:text-foreground disabled:opacity-40"
                  >
                    {pendingId === order.id ? "Cancelling…" : "Cancel"}
                  </button>
                </TableCell>
              ) : null}
            </TableRow>
          ))
        )}
      </TableBody>
    </Table>
  );
}

export function FillsTable({
  fills,
  emptyMessage = "No executions yet.",
  showUser = false,
}: {
  fills: Fill[];
  emptyMessage?: string;
  showUser?: boolean;
}) {
  return (
    <Table caption="Executions">
      <TableHeader>
        <TableRow>
          <TableHead>Executed</TableHead>
          {showUser ? <TableHead>User</TableHead> : null}
          <TableHead>Symbol</TableHead>
          <TableHead>Side</TableHead>
          <TableHead className="text-right">Price</TableHead>
          <TableHead className="text-right">Quantity</TableHead>
          <TableHead className="text-right">Notional</TableHead>
          <TableHead className="text-right">Fee</TableHead>
          <TableHead className="text-right">Realized PnL</TableHead>
          <TableHead>Liquidity</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {fills.length === 0 ? (
          <EmptyRow colSpan={showUser ? 10 : 9} message={emptyMessage} />
        ) : (
          fills.map((fill) => (
            <TableRow key={fill.id}>
              <TableCell className="text-xs text-muted">
                {formatTimestamp(fill.executedAt)}
              </TableCell>
              {showUser ? (
                <TableCell className="text-xs text-muted">
                  {(fill as Fill & { userEmail?: string }).userEmail ?? "—"}
                </TableCell>
              ) : null}
              <TableCell className="font-medium">{fill.symbol}</TableCell>
              <TableCell>
                <Badge tone={fill.side === "BUY" ? "positive" : "negative"}>{fill.side}</Badge>
              </TableCell>
              <TableCell className="numeric text-right">{formatDecimal(fill.price)}</TableCell>
              <TableCell className="numeric text-right">
                {formatDecimal(fill.quantity, { maxFractionDigits: 4 })}
              </TableCell>
              <TableCell className="numeric text-right">{formatDecimal(fill.notional)}</TableCell>
              <TableCell className="numeric text-right">
                {formatDecimal(fill.fee, { maxFractionDigits: 4 })} {fill.feeAsset}
              </TableCell>
              <TableCell className="numeric text-right">
                {fill.realizedPnl === null ? (
                  <span className="text-faint">—</span>
                ) : (
                  <span
                    className={fill.realizedPnl.startsWith("-") ? "text-negative" : "text-brand"}
                  >
                    {formatSigned(fill.realizedPnl)}
                  </span>
                )}
              </TableCell>
              <TableCell className="text-xs text-muted">{fill.liquidityRole}</TableCell>
            </TableRow>
          ))
        )}
      </TableBody>
    </Table>
  );
}

export function LedgerTable({ entries }: { entries: LedgerEntry[] }) {
  return (
    <Table caption="Ledger entries">
      <TableHeader>
        <TableRow>
          <TableHead>Posted</TableHead>
          <TableHead>Entry type</TableHead>
          <TableHead>Account</TableHead>
          <TableHead className="text-right">Amount</TableHead>
          <TableHead>Reference</TableHead>
          <TableHead>Transaction</TableHead>
          <TableHead>Description</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {entries.length === 0 ? (
          <EmptyRow colSpan={7} message="No ledger entries for this filter." />
        ) : (
          entries.map((entry) => (
            <TableRow key={entry.id}>
              <TableCell className="text-xs text-muted">
                {formatTimestamp(entry.postedAt)}
              </TableCell>
              <TableCell>
                <Badge
                  tone={
                    entry.entryType === "FEE" || entry.entryType === "FUNDING"
                      ? "warning"
                      : "neutral"
                  }
                >
                  {titleCase(entry.entryType)}
                </Badge>
              </TableCell>
              <TableCell className="text-xs text-muted">{titleCase(entry.accountType)}</TableCell>
              <TableCell
                className={`numeric text-right ${entry.amount.startsWith("-") ? "text-negative" : "text-brand"}`}
              >
                {formatSigned(entry.amount, 2)} {entry.asset}
              </TableCell>
              <TableCell className="text-xs text-muted">{entry.referenceType ?? "—"}</TableCell>
              <TableCell className="font-mono text-[0.6875rem] text-faint">
                {entry.transactionId.slice(0, 8)}…
              </TableCell>
              <TableCell
                className="max-w-[16rem] truncate text-xs text-muted"
                title={entry.description ?? undefined}
              >
                {entry.description ?? "—"}
              </TableCell>
            </TableRow>
          ))
        )}
      </TableBody>
    </Table>
  );
}
