"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";

import { dataMode } from "@/lib/api";
import { isApiError } from "@/lib/api/errors";
import { DEMO_CREDENTIALS } from "@/lib/api/mock/fixtures";
import { useAuth } from "@/lib/auth/auth-context";
import { LoginForm } from "@/features/auth/login-form";

function LoginScreen() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { login } = useAuth();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const requested = searchParams.get("next");
  const next =
    requested && requested.startsWith("/") && !requested.startsWith("//")
      ? requested
      : "/dashboard";

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight">Sign in</h1>
      <p className="mt-1 text-sm text-muted">Access the Bitrex paper-trading terminal.</p>

      <div className="mt-6">
        <LoginForm
          pending={pending}
          serverError={error}
          onSubmit={async (values) => {
            setPending(true);
            setError(null);
            try {
              await login({ email: values.email.trim(), password: values.password });
              router.replace(next);
            } catch (cause) {
              setError(
                isApiError(cause)
                  ? cause.message
                  : "Sign-in failed. Check your connection and try again.",
              );
            } finally {
              setPending(false);
            }
          }}
          demoHint={
            dataMode === "mock" ? (
              <>
                Demo accounts — trader: {DEMO_CREDENTIALS.trader.email} /{" "}
                {DEMO_CREDENTIALS.trader.password}; admin: {DEMO_CREDENTIALS.admin.email} /{" "}
                {DEMO_CREDENTIALS.admin.password}. This build is in demo mode; no backend is
                contacted.
              </>
            ) : (
              <>
                Credentials are verified by the backend. Bitrex never stores your password in the
                browser.
              </>
            )
          }
        />
      </div>

      <p className="mt-5 text-xs text-muted">
        No account?{" "}
        <Link href="/register" className="text-brand underline-offset-2 hover:underline">
          Create a virtual account
        </Link>
      </p>
      <p className="mt-6 text-[0.6875rem] leading-relaxed text-faint">
        Paper trading only. There is no real money in this system.
      </p>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<p className="text-sm text-muted">Loading sign-in…</p>}>
      <LoginScreen />
    </Suspense>
  );
}
