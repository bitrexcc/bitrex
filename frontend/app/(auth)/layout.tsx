import Link from "next/link";

import { Logo } from "@/components/layout/logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden flex-col justify-between overflow-hidden border-r border-line bg-surface px-10 py-9 lg:flex">
        <div className="grid-lines pointer-events-none absolute inset-0 opacity-60" aria-hidden />
        <div className="relative">
          <Logo href="/" />
        </div>
        <div className="relative max-w-md">
          <p className="text-[0.6875rem] font-medium uppercase tracking-[0.18em] text-brand">
            Virtual capital. Real discipline.
          </p>
          <h2 className="mt-3 text-3xl font-semibold leading-tight tracking-tight">
            A futures terminal built for practice, not promises.
          </h2>
          <p className="mt-4 text-sm leading-relaxed text-muted">
            Balances, margin and PnL are computed by the backend and displayed here without
            reinterpretation. Nothing in this interface can move real funds — there are none.
          </p>
          <dl className="mt-8 grid grid-cols-2 gap-3 text-xs">
            <div className="rounded-panel border border-line bg-canvas/60 px-3 py-2.5">
              <dt className="text-faint">Ledger</dt>
              <dd className="mt-1 text-foreground">Double-entry, append-only</dd>
            </div>
            <div className="rounded-panel border border-line bg-canvas/60 px-3 py-2.5">
              <dt className="text-faint">Settlement</dt>
              <dd className="mt-1 text-foreground">Virtual USDT only</dd>
            </div>
            <div className="rounded-panel border border-line bg-canvas/60 px-3 py-2.5">
              <dt className="text-faint">Sessions</dt>
              <dd className="mt-1 text-foreground">Short-lived, revocable</dd>
            </div>
            <div className="rounded-panel border border-line bg-canvas/60 px-3 py-2.5">
              <dt className="text-faint">Withdrawals</dt>
              <dd className="mt-1 text-foreground">Not applicable</dd>
            </div>
          </dl>
        </div>
        <p className="relative text-[0.6875rem] leading-relaxed text-faint">
          Paper trading only. Leverage is simulated; losses are simulated; credentials are still
          real, so use a unique password.
        </p>
      </aside>

      <main className="flex flex-col">
        <div className="flex h-14 items-center justify-between px-5 lg:hidden">
          <Logo href="/" />
          <Link href="/" className="text-xs text-muted hover:text-foreground">
            Back to home
          </Link>
        </div>
        <div className="flex flex-1 items-center justify-center px-5 py-10">
          <div className="w-full max-w-sm">{children}</div>
        </div>
      </main>
    </div>
  );
}
