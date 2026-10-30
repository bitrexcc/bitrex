import { cva, type VariantProps } from "class-variance-authority";
import type { HTMLAttributes } from "react";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[0.6875rem] font-medium uppercase tracking-wide",
  {
    variants: {
      tone: {
        neutral: "border-line-strong bg-raised text-muted",
        positive: "border-brand/30 bg-brand/10 text-brand",
        negative: "border-negative/30 bg-negative/10 text-negative",
        warning: "border-warning/30 bg-warning/10 text-warning",
        info: "border-info/30 bg-info/10 text-info",
        outline: "border-line bg-transparent text-muted",
      },
    },
    defaultVariants: { tone: "neutral" },
  },
);

export interface BadgeProps
  extends HTMLAttributes<HTMLSpanElement>, VariantProps<typeof badgeVariants> {}

export function Badge({ className, tone, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ tone }), className)} {...props} />;
}

export type StatusTone = NonNullable<BadgeProps["tone"]>;

/** Maps documented status enums to tones. Unknown values fall back to neutral, never to success. */
export function statusTone(status: string): StatusTone {
  switch (status) {
    case "ACTIVE":
    case "OPEN":
    case "FILLED":
    case "SUCCESS":
    case "OK":
    case "OPERATIONAL":
    case "MAKER":
      return "positive";
    case "PARTIALLY_FILLED":
    case "PENDING_TRIGGER":
    case "DEGRADED":
    case "SUSPENDED":
    case "WARNING":
      return "warning";
    case "BLOCKED":
    case "REJECTED":
    case "CANCELED":
    case "EXPIRED":
    case "LIQUIDATED":
    case "DOWN":
    case "CRITICAL":
    case "ERROR":
    case "FAILURE":
    case "DENIED":
    case "TAKER":
      return "negative";
    case "CLOSED":
    case "LIQUIDATING":
    case "FROZEN":
    case "INFO":
      return "info";
    default:
      return "neutral";
  }
}
