import type { InputHTMLAttributes } from "react";

import { cn } from "@/lib/utils";

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "h-9 w-full rounded-md border border-line bg-canvas px-3 text-sm text-foreground placeholder:text-faint",
        "focus:border-brand/60 focus:outline-none disabled:cursor-not-allowed disabled:opacity-50",
        "aria-invalid:border-negative/70",
        className,
      )}
      {...props}
    />
  );
}
