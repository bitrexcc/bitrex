import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export function Stat({
  label,
  value,
  hint,
  tone = "neutral",
  icon,
  className,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  tone?: "neutral" | "positive" | "negative" | "warning";
  icon?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("rounded-panel border border-line bg-surface px-4 py-3", className)}>
      <div className="flex items-center justify-between gap-2">
        <p className="text-[0.6875rem] font-medium uppercase tracking-wide text-faint">{label}</p>
        {icon ? <span className="text-faint">{icon}</span> : null}
      </div>
      <p
        className={cn(
          "numeric mt-2 text-[1.05rem] font-medium",
          tone === "positive" && "text-brand",
          tone === "negative" && "text-negative",
          tone === "warning" && "text-warning",
          tone === "neutral" && "text-foreground",
        )}
      >
        {value}
      </p>
      {hint ? <p className="mt-1 text-[0.6875rem] text-faint">{hint}</p> : null}
    </div>
  );
}
