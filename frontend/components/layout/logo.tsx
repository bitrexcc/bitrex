import Link from "next/link";

import { cn } from "@/lib/utils";

/** Bitrex mark: two opposing chevrons forming a stylised "B" inside a cut frame. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 32 32"
      role="img"
      aria-label="Bitrex"
      className={cn("h-6 w-6", className)}
      fill="none"
    >
      <rect x="1" y="1" width="30" height="30" rx="7" stroke="currentColor" strokeOpacity="0.28" />
      <path d="M10 8.5h7.2a4.3 4.3 0 0 1 1.6 8.3" stroke="currentColor" strokeWidth="2.1" />
      <path d="M10 15.2h8.4a4.4 4.4 0 0 1 0 8.8H10z" stroke="currentColor" strokeWidth="2.1" />
      <path d="M10 8.5V24" stroke="currentColor" strokeWidth="2.1" />
      <circle cx="23.4" cy="8.9" r="1.6" fill="currentColor" />
    </svg>
  );
}

export function Logo({
  href = "/dashboard",
  compact = false,
  className,
}: {
  href?: string;
  compact?: boolean;
  className?: string;
}) {
  return (
    <Link
      href={href}
      className={cn("group inline-flex items-center gap-2 text-foreground", className)}
      aria-label="Bitrex home"
    >
      <LogoMark className="text-brand transition-transform group-hover:scale-105" />
      {compact ? null : (
        <span className="flex items-baseline gap-1">
          <span className="text-[0.95rem] font-semibold tracking-[0.16em]">BITREX</span>
          <span className="text-[0.6rem] font-medium uppercase tracking-[0.18em] text-faint">
            futures
          </span>
        </span>
      )}
    </Link>
  );
}
