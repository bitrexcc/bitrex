import type { ReactNode } from "react";

export function EmptyState({
  icon,
  title,
  description,
  action,
  appliedFilters,
  onResetFilters,
}: {
  icon?: ReactNode;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  appliedFilters?: string[];
  onResetFilters?: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      {icon ? <div className="mb-3 text-faint">{icon}</div> : null}
      <p className="text-sm font-medium text-foreground">{title}</p>
      {description ? <p className="mt-1 max-w-md text-xs text-muted">{description}</p> : null}
      {appliedFilters && appliedFilters.length > 0 ? (
        <p className="mt-3 flex flex-wrap items-center justify-center gap-1.5 text-[0.6875rem] text-faint">
          <span>Applied filters:</span>
          {appliedFilters.map((filter) => (
            <span key={filter} className="rounded border border-line px-1.5 py-0.5">
              {filter}
            </span>
          ))}
          {onResetFilters ? (
            <button
              type="button"
              onClick={onResetFilters}
              className="ml-1 text-brand underline-offset-2 hover:underline"
            >
              Reset
            </button>
          ) : null}
        </p>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}
