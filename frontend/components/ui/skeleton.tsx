import { cn } from "@/lib/utils";

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("animate-pulse rounded bg-elevated", className)} />;
}

export function PanelSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="rounded-panel border border-line bg-surface p-4" aria-busy="true">
      <Skeleton className="h-4 w-28" />
      <div className="mt-4 space-y-2.5">
        {Array.from({ length: rows }).map((_, index) => (
          <Skeleton key={index} className="h-6 w-full" />
        ))}
      </div>
      <span className="sr-only">Loading…</span>
    </div>
  );
}

export function StatSkeleton() {
  return (
    <div className="rounded-panel border border-line bg-surface p-4" aria-busy="true">
      <Skeleton className="h-3 w-20" />
      <Skeleton className="mt-3 h-6 w-32" />
    </div>
  );
}
