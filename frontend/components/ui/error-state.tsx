"use client";

import { AlertTriangle } from "lucide-react";

import { errorGuidance, isApiError } from "@/lib/api/errors";
import { Button } from "@/components/ui/button";

export function ErrorState({
  error,
  title = "Something went wrong",
  description,
  onRetry,
  compact = false,
}: {
  error?: unknown;
  title?: string;
  description?: string;
  onRetry?: () => void;
  compact?: boolean;
}) {
  const apiError = isApiError(error) ? error : null;
  const guidance = apiError ? errorGuidance(apiError) : null;
  const message = apiError?.message ?? description ?? "The request could not be completed.";

  return (
    <div
      role="alert"
      className={
        compact
          ? "rounded-md border border-negative/25 bg-negative/5 p-3 text-sm"
          : "flex flex-col items-center justify-center px-6 py-10 text-center"
      }
    >
      <div className={compact ? "flex items-start gap-2" : "flex flex-col items-center"}>
        <AlertTriangle
          className={
            compact ? "mt-0.5 h-4 w-4 shrink-0 text-negative" : "mb-3 h-6 w-6 text-negative"
          }
          aria-hidden
        />
        <div className={compact ? "min-w-0" : ""}>
          <p className="text-sm font-medium text-foreground">{title}</p>
          <p className="mt-1 text-xs text-muted">{message}</p>
          {guidance ? <p className="mt-1 text-xs text-warning">{guidance}</p> : null}
        </div>
      </div>

      {apiError ? (
        <dl className="mt-3 flex flex-wrap items-center justify-center gap-x-4 gap-y-1 text-[0.6875rem] text-faint">
          <div className="flex items-center gap-1">
            <dt>Code:</dt>
            <dd className="font-mono text-muted">{apiError.code}</dd>
          </div>
          {apiError.requestId ? (
            <div className="flex items-center gap-1">
              <dt>Request:</dt>
              <dd className="font-mono text-muted">{apiError.requestId}</dd>
            </div>
          ) : null}
        </dl>
      ) : null}

      {onRetry ? (
        <div className={compact ? "mt-2 pl-6" : "mt-4"}>
          <Button size="sm" variant="secondary" onClick={onRetry}>
            Try again
          </Button>
        </div>
      ) : null}
    </div>
  );
}
