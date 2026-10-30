import type { Metadata } from "next";

import { TerminalView } from "@/components/trading/terminal";

export const metadata: Metadata = { title: "Trade" };

export default async function TradePage({ params }: { params: Promise<{ symbol: string }> }) {
  const { symbol } = await params;
  return <TerminalView symbol={decodeURIComponent(symbol).toUpperCase()} />;
}
