"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { cn } from "@/lib/utils";
import { useAuth } from "@/lib/auth/auth-context";
import { RequireAuth } from "@/lib/auth/guards";
import { Logo } from "@/components/layout/logo";
import { BalanceChip } from "@/components/layout/balance-chip";
import { UserMenu } from "@/components/layout/user-menu";
import { SECONDARY_NAV, TRADING_NAV, type NavItem } from "@/components/layout/nav-items";

function isActive(pathname: string, item: NavItem): boolean {
  if (item.href === "/dashboard") return pathname === "/dashboard";
  if (item.href.startsWith("/trade/")) return pathname.startsWith("/trade/");
  return pathname === item.href || pathname.startsWith(`${item.href}/`);
}

function NavLink({ item, pathname }: { item: NavItem; pathname: string }) {
  const Icon = item.icon;
  const active = isActive(pathname, item);
  return (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[0.8125rem] transition-colors",
        active ? "bg-brand/10 text-brand" : "text-muted hover:bg-raised hover:text-foreground",
      )}
    >
      <Icon className="h-4 w-4" aria-hidden />
      <span>{item.label}</span>
    </Link>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/";
  const { isAdmin } = useAuth();

  return (
    <RequireAuth>
      <div className="flex min-h-dvh flex-col bg-canvas">
        <header className="sticky top-0 z-30 border-b border-line bg-canvas/95 backdrop-blur">
          <div className="flex h-14 items-center gap-3 px-3 sm:px-5">
            <Logo />
            <span className="ml-1 hidden items-center gap-1.5 rounded border border-line px-1.5 py-0.5 text-[0.625rem] uppercase tracking-wide text-faint sm:inline-flex">
              Paper trading
            </span>
            <div className="ml-auto flex items-center gap-2">
              <BalanceChip />
              <UserMenu />
            </div>
          </div>
        </header>

        <div className="flex flex-1">
          <aside className="hidden w-52 shrink-0 border-r border-line bg-surface/60 px-2.5 py-4 lg:block">
            <nav aria-label="Primary" className="space-y-0.5">
              {TRADING_NAV.map((item) => (
                <NavLink key={item.href} item={item} pathname={pathname} />
              ))}
            </nav>
            <div className="my-3 h-px bg-line" />
            <nav aria-label="Account" className="space-y-0.5">
              {SECONDARY_NAV.map((item) => (
                <NavLink key={item.href} item={item} pathname={pathname} />
              ))}
              {isAdmin ? (
                <Link
                  href="/admin"
                  className="flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[0.8125rem] text-warning/90 transition-colors hover:bg-warning/10"
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-warning" aria-hidden />
                  Admin console
                </Link>
              ) : null}
            </nav>
            <p className="mt-6 px-2.5 text-[0.6875rem] leading-relaxed text-faint">
              Virtual balances only. No real orders, no real money, no exchange connectivity.
            </p>
          </aside>

          <main className="min-w-0 flex-1">{children}</main>
        </div>

        <nav
          aria-label="Primary mobile"
          className="sticky bottom-0 z-30 flex items-center justify-around border-t border-line bg-surface/95 px-1 py-1.5 backdrop-blur lg:hidden"
        >
          {TRADING_NAV.slice(0, 5).map((item) => {
            const Icon = item.icon;
            const active = isActive(pathname, item);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "flex min-w-[3.25rem] flex-col items-center gap-0.5 rounded px-1 py-1 text-[0.625rem]",
                  active ? "text-brand" : "text-faint",
                )}
              >
                <Icon className="h-4 w-4" aria-hidden />
                {item.label}
              </Link>
            );
          })}
        </nav>
      </div>
    </RequireAuth>
  );
}
