"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { LockKeyhole, ShieldAlert } from "lucide-react";

import { useAuth } from "@/lib/auth/auth-context";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/ui/error-state";
import { PanelSkeleton } from "@/components/ui/skeleton";

/**
 * Route guards are a UX convenience only. The backend enforces authorization for every request
 * (`docs/SECURITY.md` §3); hiding a route never protects data.
 */

export function RequireAuth({ children }: { children: React.ReactNode }) {
  const { status, retry } = useAuth();
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    if (status === "anonymous") {
      const next = encodeURIComponent(pathname || "/dashboard");
      router.replace(`/login?next=${next}`);
    }
  }, [status, pathname, router]);

  if (status === "loading") {
    return (
      <div className="space-y-4 p-6">
        <PanelSkeleton rows={3} />
        <PanelSkeleton rows={6} />
      </div>
    );
  }

  if (status === "blocked") {
    return (
      <div className="mx-auto flex min-h-[70vh] max-w-lg items-center px-6">
        <div className="w-full rounded-panel border border-line bg-surface p-8 text-center">
          <ShieldAlert className="mx-auto h-10 w-10 text-negative" aria-hidden />
          <h1 className="mt-4 text-lg font-semibold">Account blocked</h1>
          <p className="mt-2 text-sm text-muted">
            This account cannot sign in or trade. Ledger history and positions are unchanged.
            Contact an administrator if you believe this is a mistake.
          </p>
          <p className="mt-4 text-xs text-faint">
            Signed out locally. The server enforces the block on every request.
          </p>
        </div>
      </div>
    );
  }

  if (status === "anonymous") {
    return (
      <div className="mx-auto max-w-lg px-6 py-16">
        <ErrorState
          title="Sign in required"
          description="Redirecting to the sign-in screen…"
          onRetry={retry}
        />
      </div>
    );
  }

  return <>{children}</>;
}

export function RequireAdmin({ children }: { children: React.ReactNode }) {
  const { user, status } = useAuth();

  if (status === "loading") {
    return (
      <div className="space-y-4 p-6">
        <PanelSkeleton rows={4} />
      </div>
    );
  }

  if (!user?.roles.includes("ADMIN")) {
    return (
      <div className="mx-auto flex min-h-[60vh] max-w-xl items-center px-6">
        <div className="w-full rounded-panel border border-line bg-surface p-8 text-center">
          <LockKeyhole className="mx-auto h-9 w-9 text-warning" aria-hidden />
          <h1 className="mt-4 text-lg font-semibold">Not authorised</h1>
          <p className="mt-2 text-sm text-muted">
            The admin console requires the <span className="text-foreground">ADMIN</span> role. This
            screen is presentation only — the API rejects admin requests without that role (`403
            ADMIN_REQUIRED`).
          </p>
          <div className="mt-6 flex justify-center">
            <Button asChild variant="secondary">
              <Link href="/dashboard">Back to terminal</Link>
            </Button>
          </div>
        </div>
      </div>
    );
  }

  return <>{children}</>;
}
