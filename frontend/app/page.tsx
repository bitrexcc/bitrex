"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ArrowRight, BarChart3, Layers, ShieldCheck, Wallet } from "lucide-react";

import { useAuth } from "@/lib/auth/auth-context";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/layout/logo";

const FEATURES = [
  {
    icon: BarChart3,
    title: "Perpetual futures, simulated",
    body: "Long and short perpetual contracts on major pairs, with mark prices, leverage and margin shown exactly as the API reports them.",
  },
  {
    icon: Layers,
    title: "Positions and orders, separated",
    body: "An order is an intent, a fill is an execution, a position is net exposure. Bitrex never conflates them — and neither does this interface.",
  },
  {
    icon: Wallet,
    title: "A real ledger, virtual money",
    body: "Balances are derived from an append-only double-entry ledger on the backend. The interface displays balances; it never invents them.",
  },
  {
    icon: ShieldCheck,
    title: "Honest about what exists",
    body: "No fabricated prices, no mock success responses. When an endpoint is missing, the screen says so instead of pretending.",
  },
];

export default function LandingPage() {
  const { status } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "authenticated") router.replace("/dashboard");
  }, [status, router]);

  return (
    <main className="min-h-dvh bg-canvas">
      <div className="grid-lines">
        <header className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
          <Logo href="/" />
          <div className="flex items-center gap-2">
            <Button asChild variant="ghost" size="sm">
              <Link href="/login">Sign in</Link>
            </Button>
            <Button asChild size="sm">
              <Link href="/register">Open demo account</Link>
            </Button>
          </div>
        </header>

        <section className="mx-auto max-w-6xl px-5 pb-20 pt-16 sm:pt-24">
          <p className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-[0.6875rem] uppercase tracking-[0.16em] text-muted">
            <span className="h-1.5 w-1.5 rounded-full bg-brand" aria-hidden />
            Paper trading simulator
          </p>
          <h1 className="mt-6 max-w-3xl text-4xl font-semibold leading-[1.1] tracking-tight sm:text-6xl">
            Practise the perpetuals market
            <span className="text-brand"> before it costs you anything.</span>
          </h1>
          <p className="mt-5 max-w-2xl text-sm leading-relaxed text-muted sm:text-base">
            Bitrex is a cryptocurrency futures trading simulator. Every balance is virtual, every
            order is paper, and no exchange connection exists. What remains is the part that
            matters: reading positions, managing margin, and staying disciplined under leverage.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <Button asChild size="lg">
              <Link href="/register">
                Create a virtual account <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            </Button>
            <Button asChild size="lg" variant="secondary">
              <Link href="/login">Sign in to the terminal</Link>
            </Button>
          </div>
          <p className="mt-4 text-xs text-faint">
            Not a real exchange, broker, or investment service. No deposits, no withdrawals, no
            real-money settlement.
          </p>

          <div className="mt-16 grid gap-3 sm:grid-cols-2">
            {FEATURES.map((feature) => {
              const Icon = feature.icon;
              return (
                <div
                  key={feature.title}
                  className="rounded-panel border border-line bg-surface/80 p-5"
                >
                  <Icon className="h-5 w-5 text-brand" aria-hidden />
                  <h2 className="mt-3 text-sm font-semibold">{feature.title}</h2>
                  <p className="mt-1.5 text-xs leading-relaxed text-muted">{feature.body}</p>
                </div>
              );
            })}
          </div>

          <div className="mt-10 rounded-panel border border-line bg-surface px-5 py-4">
            <h2 className="text-xs font-medium uppercase tracking-wide text-faint">
              Build status, stated plainly
            </h2>
            <p className="mt-2 text-sm text-muted">
              The backend is not implemented. This frontend is complete against the documented
              contract in <code className="font-mono text-foreground">docs/API.md</code> and runs in
              an explicitly labelled demo mode until the API exists. Sign-in, orders and admin data
              come from either the real API or that labelled demo adapter — never from a silent
              fallback.
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
