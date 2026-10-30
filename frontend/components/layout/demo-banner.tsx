import { FlaskConical } from "lucide-react";

import { DEMO_CREDENTIALS } from "@/lib/api/mock/fixtures";

/**
 * Permanent, non-dismissible demo marker. Rendered whenever `NEXT_PUBLIC_DATA_MODE=mock`, so no
 * simulated price, balance, or statistic can be mistaken for backend data.
 */
export function DemoBanner() {
  return (
    <div className="border-b border-warning/25 bg-warning/10 px-4 py-1.5 text-center text-[0.6875rem] text-warning">
      <span className="inline-flex flex-wrap items-center justify-center gap-x-2 gap-y-1">
        <FlaskConical className="h-3.5 w-3.5" aria-hidden />
        <strong className="font-semibold uppercase tracking-wide">Demo data</strong>
        <span className="text-warning/80">
          Simulated prices and balances from the local mock adapter. No backend, no exchange, no
          real money. Sign in as {DEMO_CREDENTIALS.trader.email} /{" "}
          {DEMO_CREDENTIALS.trader.password} or {DEMO_CREDENTIALS.admin.email} /{" "}
          {DEMO_CREDENTIALS.admin.password}.
        </span>
      </span>
    </div>
  );
}
