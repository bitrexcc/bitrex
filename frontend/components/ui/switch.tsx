"use client";

import { cn } from "@/lib/utils";

/**
 * A small accessible toggle built on a native checkbox. Used only for non-financial UI preferences
 * and admin feature-flag drafts (which still require explicit confirmation before saving).
 */
export function Switch({
  checked,
  onCheckedChange,
  label,
  description,
  disabled,
  id,
}: {
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  label: string;
  description?: string;
  disabled?: boolean;
  id?: string;
}) {
  return (
    <label
      htmlFor={id}
      className={cn(
        "flex cursor-pointer items-start justify-between gap-4",
        disabled && "cursor-not-allowed opacity-60",
      )}
    >
      <span className="min-w-0">
        <span className="block text-sm text-foreground">{label}</span>
        {description ? (
          <span className="mt-0.5 block text-xs text-muted">{description}</span>
        ) : null}
      </span>
      <span className="relative mt-0.5 inline-flex h-5 w-9 shrink-0 items-center rounded-full border border-line-strong bg-elevated transition-colors has-[:checked]:border-brand/60 has-[:checked]:bg-brand/25">
        <input
          id={id}
          type="checkbox"
          className="peer sr-only"
          checked={checked}
          disabled={disabled}
          onChange={(event) => onCheckedChange(event.target.checked)}
        />
        <span
          aria-hidden
          className="h-3.5 w-3.5 translate-x-1 rounded-full bg-faint transition-transform peer-checked:translate-x-[1.15rem] peer-checked:bg-brand"
        />
      </span>
    </label>
  );
}
