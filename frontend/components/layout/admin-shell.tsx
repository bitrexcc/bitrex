"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { ArrowLeft, ShieldCheck } from "lucide-react";

import { cn } from "@/lib/utils";
import { useAuth } from "@/lib/auth/auth-context";
import { RequireAdmin, RequireAuth } from "@/lib/auth/guards";
import { Logo } from "@/components/layout/logo";
import { ADMIN_NAV } from "@/components/layout/nav-items";

export function AdminShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname() || "/admin";
  const { user } = useAuth();

  return (
    <RequireAuth>
      <RequireAdmin>
        <div className="flex min-h-dvh flex-col bg-canvas">
          <header className="sticky top-0 z-30 border-b border-line bg-surface/95 backdrop-blur">
            <div className="flex h-14 items-center gap-3 px-3 sm:px-5">
              <Logo href="/admin" />
              <span className="inline-flex items-center gap-1.5 rounded border border-warning/30 bg-warning/10 px-1.5 py-0.5 text-[0.625rem] font-medium uppercase tracking-wide text-warning">
                <ShieldCheck className="h-3 w-3" aria-hidden /> Admin
              </span>
              <div className="ml-auto flex items-center gap-3">
                <span className="hidden text-xs text-faint sm:block">{user?.email}</span>
                <Link
                  href="/dashboard"
                  className="inline-flex items-center gap-1.5 rounded-md border border-line px-2 py-1.5 text-xs text-muted transition-colors hover:text-foreground"
                >
                  <ArrowLeft className="h-3.5 w-3.5" aria-hidden /> Terminal
                </Link>
              </div>
            </div>
            <nav
              aria-label="Admin sections"
              className="scroll-thin flex items-center gap-1 overflow-x-auto border-t border-line/70 px-2 py-1"
            >
              {ADMIN_NAV.map((item) => {
                const active =
                  item.href === "/admin" ? pathname === "/admin" : pathname.startsWith(item.href);
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                    className={cn(
                      "inline-flex items-center gap-1.5 whitespace-nowrap rounded px-2.5 py-1.5 text-xs transition-colors",
                      active
                        ? "bg-raised text-foreground"
                        : "text-muted hover:bg-raised hover:text-foreground",
                    )}
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden />
                    {item.label}
                  </Link>
                );
              })}
            </nav>
          </header>
          <main className="min-w-0 flex-1">{children}</main>
        </div>
      </RequireAdmin>
    </RequireAuth>
  );
}
